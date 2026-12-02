# Voice Shopping Assistant Integration

Prepared by Betty

MCP search, TTS, and ProofAgent for the voice product assistant. Extract the project ZIP into a separate working directory. It includes `betty_integration/` and the corresponding version of the voice assistant source. Run the commands below from the project root.

## Setup

Use a Python 3.11+ virtual environment and install both sets of requirements.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r betty_integration/requirements-eval.txt
```

Merge the relevant values from `betty_integration/env.example` into the repository's `.env`. Keep `.env`, `.betty-run/`, recordings and run artifacts out of version control unless the team has reviewed the files it intends to submit.

- `SERPER_API_KEY` authorizes U.S. shopping searches. [Serper](https://serper.dev/)
- `OPENAI_API_KEY` is used for catalog embeddings, voice transcription, TTS, the configured model router, and the default ProofAgent judge. Set `AGENT_LLM_MODEL=gpt-4.1-mini` to reproduce the evaluated configuration. The judge model is independently configurable.
- `CATALOG_SEARCH_FUNCTION` is an optional override. Leave it blank to use Minhae’s `rag.retriever.rag_search` directly through the MCP server. A custom `module:function` accepts `(query: str, constraints: dict)` and returns ranked mappings.

A catalog row requires a stable `id` (aliases `sku`, `asin`), `title`, numeric USD `price_usd` (alias `price`) and stable `document_id` (alias `doc_id`). Include `category` using the graph's taxonomy, along with `brand`, `rating`, `ingredients`, `product_type` and `eco_evidence` as available. Unknown prices are omitted from the priced candidate list. The team catalog covers Beauty & Personal Care and Electronics. The adapter preserves category paths, connectivity evidence in titles/features and price provenance. Preserve actual product attributes if you map categories. A refill field or certification can support a specific claim when the cited record states it. Missing evidence stays missing.

Extract the team’s `catalog-data.zip` into the project root so the two default paths are `data/processed/products.jsonl` and `data/index/`. Use the same embedding model as the index. The integrated entry points below explicitly inject tools into the newest LangGraph, including its existing price reconciler. For the complete demo, use these entry points in the UI or CLI.

## Preflight before live testing

```sh
python -m betty_integration.preflight --fixture
python -m betty_integration.preflight
python -m betty_integration.preflight --catalog-query 'wireless earbuds'
```

The first command runs a two-tool comparison using the offline router and fictional data. The second checks whether credentials are configured, whether the catalog callable imports, and whether the MCP tools are discoverable. It never prints credential values. The catalog-only command can verify the real RAG adapter before the web or speech services are ready. It calls the configured catalog implementation, which may use its own embedding provider.

## MCP discovery and demo

```sh
python -m betty_integration.app --fixture --list-tools
python -m betty_integration.app --fixture --query \
  'Compare our catalog and online prices for wireless earbuds under $100.'
python -m betty_integration.app --query \
  'Compare our catalog and online prices for wireless earbuds under $100.'
python -m betty_integration.app --audio query.wav --mp3 .betty-run/answer.mp3
```

The client starts a stdio subprocess, initializes it, discovers both tools and injects synchronous adapters into Cyrus's graph. The server can also be launched directly with `python -m betty_integration.server` for a stdio client.

| Tool | Arguments | Evidence returned |
|---|---|---|
| `rag.search` | Required `query` and optional `constraints` | Ranked catalog items, numeric USD prices, private document IDs |
| `web.search` | Required `query` and optional `constraints` | Shopping listings with HTTPS source URLs and explicitly reported single USD prices. Availability is optional. |

Constraints are `budget_usd`, `brand`, `category`, `product_type`, `connectivity`, and `eco_friendly`. Tool output is `{"products": [...], "fixture": bool}`. Both tools use a bounded in-memory cache with a default 120-second TTL. The public provider has a per-server minimum interval between uncached requests. Maintain one assistant session across repeated searches to reuse the cache. A live provider error is surfaced by the caller. Logs at `.betty-run/mcp.jsonl` record requests, timestamps, cache status, results and source references. The log includes query text and catalog records. Use synthetic queries for shared examples and review the log before sharing it.

The live provider returns an indexed listing price as observed during search. The listing can be stale or refer to a different size or seller. Keep each price with its source. Treat catalog and listing records as distinct unless there is evidence of product identity and size. Check the underlying merchant before describing availability or a price as confirmed. Fixture mode marks all test rows and stays off by default.

## UI interface

```python
from betty_integration.app import open_assistant

with open_assistant() as assistant:
    result = assistant.run(audio="query.wav", speech=True)

# Render answer, user_query, products, comparisons, citations and execution_steps in the UI.
# Play result["audio_bytes"] as audio/mpeg. Display result["speech_text"] if desired.
```

Use `assistant.run(query="…", speech=True)` for a typed query. Show each product's source. The voice output is a short summary derived from the answer and its products. Measure the actual playback duration for the final demo. Voice synthesis requests use the following instruction.

> Speak clearly at a brisk conversational pace. Read prices naturally.

## Evaluation

```sh
python -m unittest betty_integration.test_integration -v

python -m betty_integration.evaluate \
  --out .betty-run/eval \
  --voice-wav catalog-query.wav --voice-budget 15 \
  --voice-wav comparison-query.wav --voice-budget 20 \
  --run-proofagent
```

Record the catalog and comparison prompts in `scenarios.json` as PCM WAV clips and listen to the generated MP3s. The scripted cases cover budget, citation presence, routing, comparison, ambiguity and unsupported claims. Review each case's criterion manually, especially for chemical-safety language and same-item identification. The automated checks are deliberately limited to what can be verified from the structured output. The ProofAgent callback exercises Cyrus's graph with the two real MCP adapters and passes actual tool calls and evidence to the judge. The companion voice checks traverse ASR, the same graph, and TTS. ProofAgent's text judge does not assess playback audio quality. [ProofAgent Harness](https://www.proofagent.ai/harness/docs)

The evaluator writes the reproducible settings, scenario evidence, voice evidence, and ProofAgent JSON and Markdown scorecards on a successful run. Include at least two observed failures using this structure for each:

1. Record the case ID, input, expected behavior and observed answer.
2. Cite the exact transcript, tool response or execution step that locates the first failing stage.
3. Describe one concrete fix and the expected result of rerunning the case.

For prompt disclosure, the ProofAgent role, goal, scenario guidance and TTS instruction are in `evaluate.py`, `scenarios.json` and `speech.py`. The running model router and the judge both use `ROUTER_SYSTEM_PROMPT` from `agent.py`. The answer and grounding checks are assembled by Python from tool evidence.

## Verification status

The local test suite covers MCP discovery and calls over a real stdio session, fixture source identifiers, cache, rate-limit behavior, a LangGraph integration using the documented adapter contract, and the Serper and OpenAI request formats with simulated provider responses. The integrated project was also run against Cyrus’s original source. See the separate fixture evidence and failure analysis for those results. Live verification requires the shared catalog and locally configured API credentials. See the accompanying scorecard, scenario evidence and guarded demo audio for the evaluated configuration.

## Live ProofAgent guardrail

Set `PROOFAGENT_NANO_API_KEY` in the local `.env` and set `PROOFAGENT_GUARD=1` for the presentation. Use this integration's `open_assistant` entry point for the UI. It calls a separate local MCP bridge to the official ProofAgent Nano scan API. It checks text input after ASR and before LangGraph, then checks the outgoing answer before display or TTS. BLOCK, REVIEW, unexpected results, and connectivity failures stop the affected step. When Nano masks output, the application displays the masked text and suppresses the raw structured result. A FLAG without redaction permits the result and is recorded distinctly in the execution trace. The bundled env example has empty credential fields.

The assistant accepts up to 2,000 characters and scans the full accepted request before routing. The MCP schema keeps its 500-character query limit. For longer shopping requests, the adapter sends the router’s extracted brand, connectivity, product type and category as search terms and passes the structured constraints separately. The evaluation also writes `input-stage-evidence.json`, which records whether each invocation reached the guard, router and search tools.

The ProofAgent runtime guardrail runs separately from scorecard generation. Verify a plain product query and a synthetic blocked request with `PROOFAGENT_GUARD=1` before running a formal evaluation. The execution trace shows each guard decision. The local bridge has tests with simulated provider responses.

[Official ProofAgent Nano integration](https://www.proofagent.ai/guard)

## ProofAgent shopping controls

The evaluation pins three normal customer scenarios with explicit tool expectations. These cover catalog-only, web-only and catalog-plus-web search. The planner adapter restores the exact prompts if the harness turns them into follow-ups or selects other questions. The evaluator passes the actual tool results to ProofAgent, which grades them. When a reply is blocked, only the names of already-run tools are retained for scoring.

Use `python -m betty_integration.evaluate --out .betty-run/eval --turns 30 --scorecard-only` to rerun only the scorecard and retain the existing acceptance and voice evidence. Use a fresh output directory if the runs need to be compared. The `INCOMPLETE` status indicates missing scoring evidence and should be reported as such.
