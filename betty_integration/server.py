"""Stdio MCP server with tool schemas, bounded cache, rate limiting and JSON audit logs."""

import json
import os
import sys
from collections import OrderedDict
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from .search import MAX_SEARCH_QUERY_CHARS, catalog_search, fixture_search, web_search

load_dotenv(".env")
mcp = FastMCP("voice-product-search")
Query = Annotated[str, Field(min_length=1, max_length=MAX_SEARCH_QUERY_CHARS)]


class SearchConstraints(BaseModel):
    budget_usd: float | None = Field(default=None, ge=0)
    brand: str | None = Field(default=None, max_length=150)
    category: str | None = Field(default=None, max_length=150)
    product_type: str | None = Field(default=None, max_length=150)
    connectivity: Literal["wireless", "wired"] | None = None
    eco_friendly: bool | None = None


class SearchResult(BaseModel):
    products: list[dict]
    fixture: bool


class SearchService:
    def __init__(self):
        self.fixture = os.getenv("BETTY_FIXTURE") == "1"
        self.ttl = int(os.getenv("SEARCH_CACHE_TTL", "120"))
        self.live_interval = float(os.getenv("WEB_SEARCH_INTERVAL", "1.0"))
        if not 60 <= self.ttl <= 300 or not 0.1 <= self.live_interval <= 60:
            raise ValueError("Use TTL 60–300 seconds and a web interval of 0.1–60 seconds.")
        self.log_path = Path(os.getenv("MCP_AUDIT_PATH", ".betty-run/mcp.jsonl"))
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache = OrderedDict()
        self.lock = Lock()
        self.next_live_call = 0.0

    def run(self, name, query, constraints):
        query = query.strip()
        if not query:
            raise ToolError("The search query must contain text.")
        parameters = constraints.model_dump(exclude_none=True)
        key = (name, query, json.dumps(parameters, sort_keys=True))
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(), "tool": name,
            "request": {"query": query, "constraints": parameters},
            "fixture": self.fixture,
        }
        try:
            with self.lock:
                now = monotonic()
                cached = self.cache.get(key)
                if cached and cached[0] > now:
                    products = cached[1]
                    self.cache.move_to_end(key)
                    event["status"] = "cache_hit"
                else:
                    provider = catalog_search if name == "rag.search" else web_search
                    if self.fixture:
                        provider = partial(fixture_search, web=name == "web.search")
                    elif name == "web.search":
                        if now < self.next_live_call:
                            raise ToolError("Web search rate limit reached. Retry shortly.")
                        self.next_live_call = now + self.live_interval
                    products = provider(query, parameters)
                    self.cache[key] = (monotonic() + self.ttl, products)
                    self.cache.move_to_end(key)
                    if len(self.cache) > 128:
                        self.cache.popitem(last=False)
                    event["status"] = "ok"
            event["response"] = products
            return SearchResult(products=products, fixture=self.fixture)
        except ToolError:
            event["status"] = "tool_error"
            raise
        except Exception as exc:
            event.update(status="provider_error", error_type=type(exc).__name__)
            raise ToolError(f"{name} failed ({type(exc).__name__}). Check provider configuration.") from None
        finally:
            with self.lock, self.log_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")


service = SearchService()


@mcp.tool(name="rag.search")
def rag_search(query: Query, constraints: SearchConstraints | None = None) -> SearchResult:
    """Search the local catalog. Results carry stable private document IDs."""
    return service.run("rag.search", query, constraints or SearchConstraints())


@mcp.tool(name="web.search")
def search_web(query: Query, constraints: SearchConstraints | None = None) -> SearchResult:
    """Search public U.S. shopping listings; prices are search snapshots."""
    return service.run("web.search", query, constraints or SearchConstraints())


if __name__ == "__main__":
    if sys.platform == "win32" and not service.fixture and not os.getenv("CATALOG_SEARCH_FUNCTION", "").strip():
        # Initializing NumPy's native modules for the first time from the MCP
        # event loop can hang on Windows. Load the default catalog dependencies
        # before the loop starts; this makes no embedding/provider requests.
        import rag.retriever  # noqa: F401
    mcp.run(transport="stdio")
