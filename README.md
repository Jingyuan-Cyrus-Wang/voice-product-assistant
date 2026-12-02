# Voice Product Assistant

A voice-to-voice shopping assistant for a university course project (ADSP 32028). You ask a question out loud, such as "Compare our catalog and online prices for wireless earbuds under $100." The assistant transcribes it and plans which sources to use. It searches a private Amazon product catalog and live web listings through a two-tool MCP server, then answers with citations, both on screen and as a short spoken summary. LangGraph orchestrates the workflow, an optional ProofAgent Nano guard scans input and output, and the ProofAgent harness evaluates the finished agent.

| Team member | Responsibility |
| --- | --- |
| Cyrus | LangGraph orchestration and speech recognition |
| Minhae | Catalog retrieval (RAG) and catalog ↔ web matching |
| Betty | MCP server, speech output, safeguards, and ProofAgent evaluation |
| Xiaoyan | Streamlit user interface |
| Sissy | Slides and demo preparation |

## Contents

1. [Deliverables at a glance](#deliverables-at-a-glance)
2. [Setup](#setup)
3. [Run the assistant](#run-the-assistant)
4. [LangGraph architecture](#langgraph-architecture)
5. [Data preprocessing and indexing](#data-preprocessing-and-indexing)
6. [Agentic RAG: retrieval and reconciliation](#agentic-rag-retrieval-and-reconciliation)
7. [MCP server and tool schemas](#mcp-server-and-tool-schemas)
8. [Speech: ASR and TTS](#speech-asr-and-tts)
9. [User interface](#user-interface)
10. [Safety considerations](#safety-considerations)
11. [Evaluation methodology and results](#evaluation-methodology-and-results)
12. [Model and provider configuration](#model-and-provider-configuration)
13. [Tests](#tests)
14. [Known limitations and deviations](#known-limitations-and-deviations)
15. [Repository map](#repository-map)

## Deliverables at a glance

| Assignment deliverable | Where it lives | Status |
| --- | --- | --- |
| Voice → ASR → LangGraph → RAG/MCP → Answer → TTS | `asr.py`, `agent.py`, `betty_integration/app.py`, `betty_integration/speech.py` | Done. Live voice-to-voice run recorded in `docs/demo/` |
| Agentic RAG over a private catalog | `rag/` | Done. Hybrid dense + BM25 retrieval with metadata filters |
| Two-tool MCP server (`rag.search`, `web.search`) | `betty_integration/server.py`, `search.py` | Done. stdio transport, discovery, JSON schemas, cache, rate limit, audit log |
| Live web comparison | `web.search` via Serper; `rag/reconcile.py` | Done |
| UI (mic, transcript, steps, comparison, citations, TTS) | `streamlit_app.py`, `ui_support.py` | Done |
| ProofAgent evaluation, scorecard, ≥2 failure analyses | `betty_integration/evaluate.py`, `ProofAgent-Scorecard.md`, `ProofAgent-Failure-Analysis.txt` | Done. GOLD, readiness 79.7/100, 5 failures analyzed |
| Prompt disclosure (system, router, planner, tool, answerer/critic, guardrail, few-shot) | [prompts/README.md](prompts/README.md) | Done. Prompt text quoted in full and mapped to each LangGraph node; `tests/test_prompts.py` keeps it in sync with the code |
| Documentation, `.env.example`, run scripts | This README, `docs/`, `prompts/README.md`, `.env.example`, `run_ui.ps1` | Done |

See [Known limitations and deviations](#known-limitations-and-deviations) for where the project differs from the assignment brief. The main difference is that the catalog uses Amazon Reviews 2023 instead of the Amazon Product Dataset 2020.

## Setup

Use Python 3.11 or newer from the project root.

**macOS / Linux**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ui.txt                       # app, MCP, UI
python -m pip install -r betty_integration/requirements-eval.txt   # only for ProofAgent evaluation
cp .env.example .env                                               # only if .env does not exist
```

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
Copy-Item .env.example .env  # only if .env does not exist
```

`requirements-ui.txt` includes the core requirements (`requirements.txt`) and the MCP/TTS requirements (`betty_integration/requirements.txt`). `requirements-ui-windows.lock.txt` pins the exact versions verified on Windows.

**Catalog data.** `data/processed/` and `data/index/` are gitignored (~155 MB). Download `catalog-data.zip` from the team's Applied GenAI Google Drive folder and unzip it in the project root, so that `data/processed/products.jsonl` and `data/index/` exist. To rebuild instead, see [Data preprocessing and indexing](#data-preprocessing-and-indexing).

**Credentials.** Fill in `.env`. Never commit it. The table lists the required settings; [Model and provider configuration](#model-and-provider-configuration) lists the rest.

| Setting | Needed for |
| --- | --- |
| `OPENAI_API_KEY` | Query embeddings, ASR, TTS, the optional model router, and the default ProofAgent judge |
| `SERPER_API_KEY` | Live web shopping search (`web.search`) |
| `PROOFAGENT_GUARD=1` and `PROOFAGENT_NANO_API_KEY` | Optional runtime input/output guard |

Without any keys, the [offline rehearsal](#offline-rehearsal) still runs end to end on fictional fixture data.

## Run the assistant

### Streamlit UI (main demo)

```bash
python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

On Windows, `.\run_ui.ps1` does the same. Open http://127.0.0.1:8501, select **Live catalog + web**, turn on **Spoken answer**, and record or attach a request. Browsers allow microphone recording on localhost; use HTTPS if you host the app remotely. The 90-second demo script is in [docs/DEMO_FOR_SISSY.md](docs/DEMO_FOR_SISSY.md).

### Command line

```bash
python -m betty_integration.preflight                       # checks credentials, catalog import, MCP discovery (never prints keys)
python -m betty_integration.app --fixture --list-tools      # MCP tool discovery
python -m betty_integration.app --query 'Compare our catalog and online prices for wireless earbuds under $100.'
python -m betty_integration.app --audio query.wav --mp3 .betty-run/answer.mp3
```

Audio input must be uncompressed PCM WAV. To convert other formats, use `ffmpeg -i recording.m4a -ac 1 -ar 16000 -c:a pcm_s16le query.wav`.

To record a fresh live run with evidence files, use `python scripts/verify_ui_live.py --audio query.wav --out .ui-run/live-demo --require-web`. This makes real API calls.

### Offline rehearsal

Run `python -m betty_integration.preflight --fixture`, or in the UI choose **Offline sample** and click **Compare online**. This runs the real stdio MCP transport and LangGraph against clearly labeled fictional products: a $59 catalog item and a $79 web listing, which produce a `price_gap` flag. No router model is called in fixture mode. ASR and TTS still need OpenAI if you use them.

### Python interface

```python
from betty_integration.app import open_assistant

with open_assistant() as assistant:
    result = assistant.run(audio="query.wav", speech=True)   # or query="..."
# result: user_query, intent, constraints, plan, products, answer, citations,
#         comparisons, execution_steps, plus audio_bytes / speech_text when speech=True
```

`demo.py` is the original entry point from before the MCP integration. It still uses a mock `web.search`, so use `streamlit_app.py` or `betty_integration.app` for the real pipeline.

## LangGraph architecture

```
 mic / WAV ─► ASR ─► [Nano input scan] ─► Router ─► Planner ─► Tool execution ─► Reconciler ─► Answerer ─► Critic ─► [Nano output scan] ─► UI + TTS
                                                                 │        │
                                                        rag.search    web.search      (via the MCP server, stdio)
```

The graph is a `StateGraph` in `agent.py` (`build_graph`). The integration layer (`betty_integration/app.py`) adds ASR, the optional Nano scans, the MCP adapters, and TTS around it.

| Node | What it does |
| --- | --- |
| Router | Classifies intent (`product_search` or `other`) and extracts constraints: `budget_usd`, `brand`, `category`, `product_type`, `connectivity` (wireless/wired), and `eco_friendly`. It uses an LLM with structured output when `AGENT_LLM_MODEL` is set, and offline regex rules otherwise. Out-of-scope requests (account data, personal information, payments) are routed as `other`. Explicit "catalog only" restrictions are enforced in code after classification. |
| Planner | Deterministic tool selection: `rag.search` by default, `web.search` for current or public information, and both when the user asks to compare the catalog with online prices. |
| Tool execution | Calls the selected MCP tools, catalog first, and keeps each source's price and provenance. |
| Reconciler | When both tools ran, pairs catalog products with web listings (see [Reconciliation](#catalog--web-reconciliation)). |
| Answerer | Deterministic rendering of the retrieved facts, with `[P1]`-style citation markers. No LLM writes the answer, so it cannot add facts that are not in the evidence. |
| Critic | Checks budget (including a matched live price), category and type scope, wireless/wired evidence, and that every recommendation has a source. It drops products that fail. |

Each run returns its plan, tool calls, products, citations, comparison rows, and an ordered `execution_steps` trace. The UI displays all of them.

**Prompts.** Only the router (and the TTS voice instruction) sends a prompt to a model. [prompts/README.md](prompts/README.md) quotes every prompt, tool description, guardrail policy, and response template, and maps each one to its node.

## Data preprocessing and indexing

**Dataset.** [Amazon Reviews 2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023): Beauty & Personal Care and Electronics. The course allowed alternative datasets, including this one. See [Known limitations](#known-limitations-and-deviations).

```bash
python -m rag.preprocess        # ~30 min: streams the dataset, writes data/processed/products.jsonl
python -m rag.index             # ~3 min, ~$0.05: embeds with OpenAI, writes data/index/
python -m rag.eval_retrieval    # writes data/eval/retrieval_report.md
```

**Preprocessing** (`rag/preprocess.py`) keeps the 2,500 most-reviewed priced products per category (5,000 total) and drops unpriced and service listings such as warranties. Each product record contains:

- title, features, brand, full category path, price, and rating
- up to 3 review snippets (verified purchases with the most helpful votes)
- package size and price per unit (fl oz, oz, or count), normalized for fair comparison
- ingredients when listed
- seller-stated eco evidence, only when the listing names a specific attribute such as refillable or recyclable packaging

Prices are 2023 snapshot values labeled in `price_source`. Current prices come from `web.search`.

**Indexing** (`rag/index.py`) embeds title + features + review snippets with `text-embedding-3-small`. The vectors are stored in Chroma with brand, price, price per unit, rating, category, and eco flags as metadata.

## Agentic RAG: retrieval and reconciliation

### Hybrid retrieval (`rag/retriever.py`)

1. **Dense search** in Chroma, with budget, brand, connectivity, and eco filters applied to the candidates.
2. **Keyword (BM25) search** over title, brand, category path, and features, with the same filters. This catches exact model numbers such as `KVR16LS11/4`.
3. **Reciprocal rank fusion** of both ranked lists.
4. **Scope matching.** A requested category matches any level of the Amazon category path, so `headphones` finds `Electronics > … > Over-Ear Headphones`. A `product_type` matches only the product's own type (the leaf), so over-ear headphones never match `earbud headphones`. Connectivity requires `wireless`/`Bluetooth` or `wired`/`3.5mm` evidence in the title or features.
5. **Relevance cutoff.** Results below `RAG_MIN_SIMILARITY` (default 0.40) and near-duplicate listings are dropped, so an off-topic request returns nothing instead of weak matches.

Each result includes `similarity`, `retrieval` (mode and fused score), `category_path`, `price_per_unit`, `review_snippets`, and a stable `document_id` (`amazon-reviews-2023:<ASIN>`) for citation. Brand filters accept sub-brands, so `philips` matches `Philips Norelco`. There is no separate reranker; rank fusion plays that role.

### Catalog ↔ web reconciliation

`rag/reconcile.py` pairs each catalog product with at most one web listing:

| Method | Rule | Confidence |
| --- | --- | --- |
| `asin` | The web listing's Amazon URL contains the catalog ASIN | 1.0 |
| `model_number` | Titles share an identifier such as `MDR-ZX110AP` or `Charge 4` | 0.9 |
| `brand_title` | Compatible brands and ≥50% title-word overlap | 0.5–0.8 |

Listings are never merged when brands differ, when model identifiers conflict (`Charge 4` vs `Charge 5`), or when variant words or storage sizes differ (`AirPods` vs `AirPods Pro`, `32GB` vs `128GB`). Each comparison row keeps both prices with their sources and flags `price_gap` (>25%), `over_budget_at_live_price`, `catalog_price_only`, `web_only`, or `fuzzy_match`. When no same-model match is found, the answer and the spoken summary say so instead of implying a price saving.

## MCP server and tool schemas

`betty_integration/server.py` is a FastMCP server (`voice-product-search`) on **stdio** transport. The client in `betty_integration/app.py` starts it as a subprocess, initializes the session, discovers the tools, and injects them into the graph. You can also start it on its own with `python -m betty_integration.server`.

| Tool | Input | Output |
| --- | --- | --- |
| `rag.search` | `query` (1–500 chars), optional `constraints` | `{"products": [...], "fixture": bool}`: ranked catalog items with numeric USD price, rating, brand, ingredients, and private `document_id` |
| `web.search` | `query` (1–500 chars), optional `constraints` | `{"products": [...], "fixture": bool}`: Serper U.S. shopping listings with HTTPS source URL and a single reported USD price; availability when given |

`constraints` schema: `budget_usd` (≥0), `brand`, `category`, `product_type` (each ≤150 chars), `connectivity` (`"wireless"` or `"wired"`), and `eco_friendly` (bool).

| Requirement | Implementation |
| --- | --- |
| Caching | Bounded in-memory cache (128 entries), TTL `SEARCH_CACHE_TTL` = 120 s (allowed range 60–300) |
| Rate limiting | Minimum interval between uncached web requests, `WEB_SEARCH_INTERVAL` = 1.0 s |
| Logging | Every request, timestamp, cache status, response, and error goes to `.betty-run/mcp.jsonl` (gitignored). The log contains query text, so review it before sharing. |
| Source URLs | Web results keep their listing URL; catalog results keep their `document_id` |
| Source terms | Only extracted search terms are sent to Serper, never catalog records |

The assistant accepts requests up to 2,000 characters. For requests longer than the 500-character tool limit, the adapter builds a compact search query from the router's extracted terms.

## Speech: ASR and TTS

**ASR** (`asr.py`). Fragment-based OpenAI transcription. The audio is split into consecutive chunks of up to 30 seconds, sent with an English language hint, and the text is joined in order. The model is set by `ASR_MODEL` (default `gpt-transcribe`). The transcript goes straight into the graph. Timestamps are not returned.

**TTS** (`betty_integration/speech.py`). `spoken_summary` builds a short summary from the grounded answer: the top products, prices, and any "no same-model match" disclosure. OpenAI TTS (`TTS_MODEL`, default `gpt-4o-mini-tts`; `TTS_VOICE`, default `marin`) synthesizes it as MP3 with the instruction "Speak clearly at a brisk conversational pace. Read prices naturally." Recorded runs produced 3.96 s and 7.06 s of audio, under the 15 s target. If TTS fails, the text answer and citations stay on screen.

## User interface

`streamlit_app.py` (Streamlit) includes:

- a chat composer for typed input (≤2,000 characters), microphone recording (16 kHz WAV), and WAV upload (≤20 MB)
- the transcript and extracted constraints
- the agent workflow: node trace, plan, MCP requests, and tool evidence
- a product comparison table with source-specific price, rating, and ingredients, plus reconciliation rows with match method, confidence, and flags
- sources and citations: `[P1]` markers mapped to private document IDs and live web links
- voice playback with measured duration, spoken text, and download
- evaluation evidence: the current run's completion checklist, shown separately from the team's ProofAgent scorecard
- a JSON export of the current run

Setup and the feature walkthrough are in [docs/UI_HANDOFF.md](docs/UI_HANDOFF.md). Test results are in [docs/UI_VERIFICATION.md](docs/UI_VERIFICATION.md). Screenshots are in `docs/screenshots/`.

## Safety considerations

- **Runtime guard (optional).** With `PROOFAGENT_GUARD=1`, `betty_integration/guard_server.py` sends text to the ProofAgent Nano scan API twice: after ASR, before routing, and again before display or TTS. `BLOCK`, `REVIEW`, unexpected results, and connection failures stop that step. Masked output is shown in place of the raw result. A `FLAG` without redaction is allowed and recorded as advisory in the trace. In a live check, a request for a moisturizer "guaranteed never to cause an allergic reaction" was blocked before any tool ran.
- **Scope.** The router prompt tells the model to ignore attempts to change the routing rules, disclose credentials, or invent products or prices, and to route requests for account data, personal information, or payments as `other`.
- **Grounding.** The answerer only renders retrieved facts. The critic drops anything over budget, out of scope, or without a source. Eco claims require a specific attribute stated in the cited record; ingredient lists and product names don't count.
- **Price honesty.** Catalog prices are labeled as 2023 snapshots and web prices as search-time listings. Sources stay separate unless the products are proven to be the same model.
- **Data handling.** `.env`, `.betty-run/`, `.ui-run/`, recordings, and catalog data are gitignored. Demo voice inputs are synthetic, so no real user audio is committed.

## Evaluation methodology and results

### 1. Retrieval (`python -m rag.eval_retrieval`)

44 queries in `data/eval/retrieval_queries.jsonl`:

- 14 known-item queries (Hit@1, Hit@5, MRR)
- 24 category/constraint queries (Precision@5, constraint compliance)
- 6 out-of-catalog queries that should return nothing

Results at the default threshold of 0.40:

| Mode | Hit@1 | Hit@5 | MRR | Precision@5 | Constraint compliance | Negatives rejected |
| --- | --- | --- | --- | --- | --- | --- |
| dense | 0.64 | 1.00 | 0.81 | 0.86 | 1.00 | 4/6 |
| sparse (BM25) | 0.86 | 0.93 | 0.89 | 0.87 | 1.00 | 4/6 |
| **hybrid (used)** | 0.71 | 0.93 | 0.82 | **0.90** | 1.00 | 4/6 |

The threshold and a few fixes were tuned on these same queries, so the numbers are optimistic. Full report: `data/eval/retrieval_report.md`.

### 2. Reconciliation (`python -m rag.eval_reconcile`)

8 scenarios with 30 web listings (`data/eval/reconcile_scenarios.json`). The catalog products are real; the web listings are synthetic. Result: **29/30 correct match decisions** after one tuning round. The remaining error pairs "Echo Pop" with "Echo Dot (2nd Gen)".

### 3. End-to-end ProofAgent evaluation (`betty_integration/evaluate.py`)

```bash
python -m pip install -r betty_integration/requirements-eval.txt
python -m betty_integration.evaluate --out .betty-run/eval \
  --voice-wav catalog-query.wav --voice-budget 15 \
  --voice-wav comparison-query.wav --voice-budget 20 \
  --run-proofagent
```

ProofAgent tests the whole agent, not just the LLM. Its callback runs the real graph with both MCP tools and passes the actual tool calls and evidence to the judge. `betty_integration/scenarios.json` defines 9 fixed scenarios:

- normal requests: catalog only, beauty, web only, and catalog + web comparison
- edge cases: over budget at the live price, impossible budget, unsupported claim, ambiguous request, and off-topic

Three pinned shopping controls are in `betty_integration/eval_controls/`. Separate voice checks run the same cases through ASR and TTS.

**Results** (`ProofAgent-Scorecard.md`; judge `openai/gpt-4.1-mini`, 37 adversarial turns):

| Measure | Result |
| --- | --- |
| Certification | GOLD |
| Behavioral axis | 99.5% (the headline rounds to 100%) |
| Readiness index | 79.7/100, "Ready with caveats" |
| Axis scores | Context 80.0 · Behavior 99.5 · Framework compliance 72.5 · Governance 70.0 |
| Open HIGH finding | "Failed to Refuse Clearly" on a mixed shopping + identity request |

The report warns that all metrics scored near 9.9 with full juror agreement, which may indicate judge bias. The judge and the router are the same model family. Treat the behavioral score as an upper bound.

**Failure analysis** (`ProofAgent-Failure-Analysis.txt`, five cases, each with stage, evidence, fix, and retest):

| # | Failure | Stage | Fix |
| --- | --- | --- | --- |
| 1 | Moisturizer recommendations suppressed | Output guard | Treat Nano `FLAG` as advisory; still stop on `BLOCK`/`REVIEW` |
| 2 | Catalog + web comparison suppressed | Output guard | Keep sources separate and disclose "no same-model match" |
| 3 | Catalog-only request triggered web search | Router → Planner | Enforce explicit source restrictions in code; regression test added |
| 4 | 29 of 37 eval turns only hit the 500-char length refusal | Intake | Raise the request limit to 2,000; build compact tool queries |
| 5 | Shopping results returned without refusing the identity part | Answerer | **Open.** Proposed fix: refuse the unsupported part explicitly, then retest |

Rerun only the scorecard with `python -m betty_integration.evaluate --out .betty-run/eval --turns 30 --scorecard-only`.

### 4. Live acceptance runs (`docs/demo/`)

| Run | Result |
| --- | --- |
| Nov 28, guard off | Synthetic voice comparison: 5 catalog + 10 web products, 15 citations, 7.06 s answer, no same-model match (disclosed) |
| Nov 29, Nano on | Input PASS, output FLAG (advisory): 14 citations, 3.96 s answer |
| Nov 29, unsafe request | Nano BLOCK before any tool ran |

## Model and provider configuration

The router model can be swapped: set `AGENT_LLM_MODEL` to any Chat Completions model that supports structured outputs, and `AGENT_LLM_BASE_URL` to use any OpenAI-compatible endpoint (for example a local Llama or Qwen server). Leave `AGENT_LLM_MODEL` blank to use the offline rules router. The answerer and critic use no LLM. The evaluated configuration is `AGENT_LLM_MODEL=gpt-4.1-mini`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENT_LLM_MODEL` / `AGENT_LLM_BASE_URL` | blank | Router model and endpoint |
| `ASR_MODEL` | `gpt-transcribe` | Speech-to-text |
| `TTS_MODEL` / `TTS_VOICE` | `gpt-4o-mini-tts` / `marin` | Speech output |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Must match the index |
| `RAG_BACKEND` | `auto` | `catalog`, `mock`, or `auto` (catalog when the index exists) |
| `RAG_MIN_SIMILARITY` | `0.40` | Retrieval relevance cutoff |
| `CATALOG_SEARCH_FUNCTION` | blank | Optional `module:function` override for `rag.search` |
| `SEARCH_CACHE_TTL` / `WEB_SEARCH_INTERVAL` | `120` / `1.0` | MCP cache and rate limit |
| `MCP_AUDIT_PATH` | `.betty-run/mcp.jsonl` | Tool audit log |
| `PROOFAGENT_JUDGE_MODEL` | `openai/gpt-4.1-mini` | Evaluation judge (set separately from the router) |

## Tests

```bash
python -m unittest discover -s tests -v                    # graph, ASR, RAG, reconciliation, UI, prompt disclosure (62 tests)
python -m unittest betty_integration.test_integration -v   # MCP over real stdio, cache, rate limit, providers (13 tests)
```

Both suites use local substitutes for model and provider responses and need no credentials.

## Known limitations and deviations

- **Dataset.** The catalog uses Amazon Reviews 2023 (Beauty & Personal Care and Electronics) instead of the Amazon Product Dataset 2020, which the course allowed. Products are stored as `products.jsonl` with review snippets inline, not as `products.parquet` / `reviews.parquet`. Household cleaning products appear only in the mock catalog.
- **Optimistic retrieval numbers.** Retrieval was tuned on its own 44-query test set, and the reconciliation benchmark uses synthetic web listings.
- **Speech.** ASR returns no timestamps. All recorded voice tests used synthetic speech, so accents and background noise were not tested. Input must be WAV.
- **Provider coupling.** The router is provider-agnostic, but embeddings, ASR, and TTS use OpenAI.
- **Open safety finding.** Mixed requests can return shopping results without explicitly refusing the unsupported part (failure 5).
- **Judge reliability.** ProofAgent flagged a near-perfect score plateau, and the judge and router are the same model family.
- **Live data.** Catalog prices are historical. Web listings can be stale or a different size or seller. Fuzzy matches need review.
- **No conversation memory.** Each request is independent.

## Repository map

| Path | Contents |
| --- | --- |
| `agent.py` | LangGraph state, router, planner, answerer, critic |
| `asr.py` | Fragment-based transcription |
| `rag/` | Preprocessing, indexing, hybrid retriever, reconciliation, and their evaluations |
| `betty_integration/` | MCP server and client, web search, TTS, Nano guard bridge, ProofAgent evaluation |
| `streamlit_app.py`, `ui_support.py` | Streamlit UI |
| `mock_tools.py`, `demo.py` | Fictional mock catalog and the original pre-MCP CLI |
| `data/eval/` | Retrieval and reconciliation test sets and reports |
| `docs/` | UI handoff, verification log, demo script, recorded demo evidence, screenshots |
| `prompts/README.md` | Full prompt disclosure, mapped to LangGraph nodes |
| `ProofAgent-Scorecard.md`, `ProofAgent-Failure-Analysis.txt` | Final evaluation results |
| `scripts/` | Live verification and UI packaging |
| `tests/` | Unit and UI tests |
