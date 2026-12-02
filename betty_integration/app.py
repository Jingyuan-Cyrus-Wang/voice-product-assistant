"""Synchronous adapter for Cyrus's LangGraph and the team's UI."""

import json
import os
import re
import sys
from contextlib import asynccontextmanager, contextmanager, nullcontext
from contextvars import ContextVar
from datetime import timedelta

from anyio.from_thread import start_blocking_portal
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .search import MAX_SEARCH_QUERY_CHARS


MAX_ASSISTANT_INPUT_CHARS = 2_000

TOOLS = ("rag.search", "web.search")
SEARCH_ENV = (
    "SERPER_API_KEY", "CATALOG_SEARCH_FUNCTION", "SEARCH_CACHE_TTL",
    "WEB_SEARCH_INTERVAL", "MCP_AUDIT_PATH", "OPENAI_API_KEY",
    "RAG_INDEX_DIR", "RAG_PRODUCTS_PATH", "RAG_MIN_SIMILARITY", "EMBEDDING_MODEL",
)


@asynccontextmanager
async def _mcp_session(module, env, expected_tools):
    parameters = StdioServerParameters(command=sys.executable, args=["-m", module], env=env)
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=25)) as session:
            await session.initialize()
            discovered = await session.list_tools()
            schemas = {tool.name: tool.inputSchema for tool in discovered.tools}
            if set(schemas) != set(expected_tools):
                raise RuntimeError(f"Expected MCP tools {expected_tools}; discovered {sorted(schemas)}.")
            yield session, schemas


@asynccontextmanager
async def _session(fixture):
    load_dotenv(".env")
    env = {key: os.environ[key] for key in SEARCH_ENV if key in os.environ}
    env["BETTY_FIXTURE"] = "1" if fixture else "0"
    async with _mcp_session("betty_integration.server", env, TOOLS) as connection:
        yield connection


@contextmanager
def connect_search(*, fixture=False):
    """Share one subprocess across UI requests or evaluation scenarios."""
    with start_blocking_portal() as portal:
        with portal.wrap_async_context_manager(_session(fixture)) as (session, schemas):
            def call(name, query, constraints):
                arguments = {"query": query, "constraints": constraints}
                reply = portal.call(session.call_tool, name, arguments)
                if reply.isError:
                    detail = " ".join(getattr(block, "text", "") for block in reply.content)
                    raise RuntimeError(f"{name}: {detail}")
                payload = reply.structuredContent
                if not isinstance(payload, dict) or not isinstance(payload.get("products"), list):
                    raise RuntimeError(f"{name} returned an unexpected MCP result.")
                if payload.get("fixture") != fixture:
                    raise RuntimeError(f"{name} returned the wrong data mode.")
                return payload["products"]

            yield call, schemas


@contextmanager
def connect_guard():
    key = os.getenv("PROOFAGENT_NANO_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Set PROOFAGENT_NANO_API_KEY before enabling the live guardrail.")
    with start_blocking_portal() as portal:
        with portal.wrap_async_context_manager(_mcp_session(
            "betty_integration.guard_server", {"PROOFAGENT_NANO_API_KEY": key}, ("proofagent.scan",),
        )) as (session, _):
            def scan(text, direction):
                try:
                    reply = portal.call(session.call_tool, "proofagent.scan", {"text": text, "direction": direction})
                    if not reply.isError and isinstance(reply.structuredContent, dict):
                        return reply.structuredContent
                except Exception:
                    pass
                return {"action": "unavailable"}
            yield scan


def _adapt_web_product(row):
    """Classify only categories supported by the listing title."""
    product = dict(row)
    from agent import _BRAND_PATTERN, _CATEGORY_PATTERNS, _PRODUCT_TYPES, _find

    title = product["title"].casefold()
    if re.search(r"\b(?:case|cover|replacement|accessory|accessories) (?:for|compatible with)\b", title):
        product["category"] = ""
        return product
    product["category"] = product.get("category") or _find(_CATEGORY_PATTERNS, title) or ""
    product_type = _find(_PRODUCT_TYPES, title)
    if product_type:
        product["product_type"] = product_type
        product["category"] = "headphones"
    if not product.get("brand") and (brand := re.search(rf"\b(?:{_BRAND_PATTERN})\b", title)):
        product["brand"] = brand[0]
    return product


class ShoppingAssistant:
    def __init__(self, call, schemas, *, fixture, guard=None):
        from agent import build_graph, _offline_route

        self.call = call
        self.schemas = schemas
        self.fixture = fixture
        self.guard = guard
        self.graph = build_graph(
            {tool: self._adapter(tool) for tool in TOOLS},
            route_query=_offline_route if fixture else None,
        )

    def _adapter(self, name):
        def search(query, constraints):
            arguments = constraints.model_dump(mode="json", exclude_none=True)
            if len(query) > MAX_SEARCH_QUERY_CHARS:
                # The full request has already reached the guard and the router.
                # Forward the extracted shopping terms, not the surrounding prose.
                fields = ("brand", "connectivity", "product_type", "category")
                terms = " ".join(arguments[field] for field in fields if arguments.get(field))
                query = terms[:MAX_SEARCH_QUERY_CHARS].strip() or "product search"
            try:
                products = self.call(name, query, arguments)
            except RuntimeError:
                _tool_trace.get().append({"name": name, "args": {"query": query, "constraints": arguments},
                                          "result": None, "error": "Search unavailable"})
                return []
            if not self.fixture and any(row.get("is_mock") for row in products):
                raise RuntimeError(f"Fixture data returned by {name} in live mode.")
            # The trace belongs to this invocation, including calls with zero results.
            traces = _tool_trace.get()
            traces.append({"name": name, "args": {"query": query, "constraints": arguments}, "result": products})
            return [_adapt_web_product(row) for row in products] if name == "web.search" else products
        return search

    def run(self, *, query=None, audio=None, speech=False):
        from .speech import synthesize

        if (query is None) == (audio is None):
            raise ValueError("Provide exactly one query or WAV path.")
        if audio is not None:
            from asr import transcribe_audio

            query = transcribe_audio(str(audio))
        if not query or not query.strip():
            raise ValueError("The query or transcript is empty.")
        query = query.strip()
        guard_steps = []
        refusal = "I cannot process this request. Please ask a product-shopping question."
        if len(query) > MAX_ASSISTANT_INPUT_CHARS:
            query = None
            guard_steps.append("Input length check: blocked")
            refusal = "Please shorten your shopping question and try again."
        elif self.guard:
            decision = self.guard(query, "input")
            guard_steps.append(f"ProofAgent input: {decision['action']}")
            if decision.get("provider_action"):
                guard_steps.append(f"Nano input verdict: {decision['provider_action']}")
            query = decision.get("text") if decision["action"] in {"allow", "masked"} else None
            if query and len(query) > MAX_ASSISTANT_INPUT_CHARS:
                query = None
                guard_steps.append("Input length check: blocked")
                refusal = "Please shorten your shopping question and try again."
        events = []
        if query:
            token = _tool_trace.set(events)
            try:
                result = self.graph.invoke({"user_query": query})
            finally:
                _tool_trace.reset(token)
            if any(call.get("error") for call in events):
                result["answer"] += " One search service was unavailable."
                result["execution_steps"].append("Search provider unavailable")
            if self.guard:
                decision = self.guard(result["answer"], "output")
                result["execution_steps"].append(f"ProofAgent output: {decision['action']}")
                if decision.get("provider_action"):
                    result["execution_steps"].append(f"Nano output verdict: {decision['provider_action']}")
                if decision["action"] == "allow" and decision.get("text"):
                    result["answer"] = decision["text"]
                else:
                    # Structured results can contain the same text as the answer.
                    # Suppress them together rather than exposing partially masked data.
                    safe_answer = (decision.get("text") if decision["action"] == "masked"
                                   else None)
                    result.update(answer=safe_answer or "I cannot display this response safely.", products=[],
                                  comparisons=[], citations=[])
                    events[:] = [{"name": call["name"], "args": {}, "result": None} for call in events]
        else:
            result = {
                "user_query": "", "intent": "other", "constraints": {},
                "plan": {"tools": [], "tool": None, "reason": "ProofAgent input check"},
                "answer": refusal,
                "products": [], "comparisons": [], "citations": [], "execution_steps": [],
            }
        if guard_steps:
            result["execution_steps"] = guard_steps + result["execution_steps"]
        result["tool_calls"] = events
        result["data_mode"] = "fixture" if self.fixture else "live"
        if speech:
            result["speech_text"], result["audio_bytes"] = synthesize(result)
        return result


# LangGraph copies execution context into its workers, and each request owns its list.

_tool_trace = ContextVar("shopping_tool_trace")


@contextmanager
def open_assistant(*, fixture=False):
    load_dotenv(".env")
    guard_enabled = not fixture and os.getenv("PROOFAGENT_GUARD") == "1"
    guard_context = connect_guard() if guard_enabled else nullcontext(None)
    with guard_context as guard, connect_search(fixture=fixture) as (call, schemas):
        yield ShoppingAssistant(call, schemas, fixture=fixture, guard=guard)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Run Cyrus's Agent with the shopping MCP tools.")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--query")
    inputs.add_argument("--audio", type=Path)
    inputs.add_argument("--list-tools", action="store_true")
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--mp3", type=Path)
    args = parser.parse_args()
    if args.list_tools:
        with connect_search(fixture=args.fixture) as (_, schemas):
            print(json.dumps(schemas, indent=2))
    else:
        if args.query is None and args.audio is None:
            parser.error("Provide --query or --audio.")
        with open_assistant(fixture=args.fixture) as assistant:
            result = assistant.run(query=args.query, audio=args.audio, speech=bool(args.mp3))
        if args.mp3:
            args.mp3.parent.mkdir(parents=True, exist_ok=True)
            args.mp3.write_bytes(result.pop("audio_bytes"))
        print(json.dumps(result, ensure_ascii=False, indent=2))
