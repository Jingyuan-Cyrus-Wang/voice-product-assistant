# Voice Product Assistant

## Integrated Streamlit UI (Xiaoyan)

The UI connects the team's catalog, real MCP web tool, ASR, TTS and optional ProofAgent runtime guard. It supports microphone recording, PCM WAV upload, typed requests, transcripts, execution logs, product comparisons, citations and evaluation evidence. Offline sample mode is explicitly labeled and requires no API calls for typed searches.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

See [UI setup and demo handoff](docs/UI_HANDOFF.md), [verification](docs/UI_VERIFICATION.md), and [prompt disclosure](prompts/README.md). Use `streamlit_app.py` for the integrated demo. The original `demo.py` instructions below describe its earlier mock-web entry point.

A university course prototype for product recommendations from typed queries or recorded English speech. Both search tools return fictional products and sample prices. Mock answers and records are explicitly labeled.

## Set up and run the text demo

From this project directory, use Python 3.11 or newer.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python demo.py 'Recommend Demo Aural headphones under $100.'
python demo.py 'Find current deals on laptops under $1,000.'
python demo.py 'Recommend an eco-friendly stainless-steel cleaner under $15.'
python demo.py 'Compare our catalog and online prices for an eco-friendly stainless-steel cleaner under $15.'
```

On Windows PowerShell, use `py -3.11 -m venv .venv` and `.\.venv\Scripts\Activate.ps1`. Each command prints JSON. These examples describe the fictional mock catalog, which is used until the private catalog is built (see [Private product catalog](#private-product-catalog-ragsearch)); set `RAG_BACKEND=mock` to keep using it afterwards. The headphones query uses `rag.search`, and the laptop query uses `web.search`. The third query returns one catalog cleaner priced at a fictional $12 and cites its refill information. The comparison uses both tools and adds a fictional $14 cleaner from the web results. Check `plan.tools`, `answer`, and `citations` to see which sources were used.

### Optional LLM routing

Copy `.env.example` to `.env` and set `OPENAI_API_KEY`. Set `AGENT_LLM_MODEL` to a Chat Completions model that supports structured outputs, such as `gpt-5.4-mini`. Use `AGENT_LLM_BASE_URL` for an OpenAI-compatible text endpoint. The router uses the model to classify intent and extract constraints. A blank `AGENT_LLM_MODEL` enables the offline rules-based router for the catalog's main Electronics and Beauty & Personal Care categories (for example headphones, speakers, smartwatches, mice, moisturizers, serums, shampoos, sunscreens, and shavers), household cleaning products, a set of common brand names, headphone types (earbuds, over-ear, on-ear), wireless or wired connectivity, and USD budgets. With either router, headphone types are normalized to the catalog's labels (`earbud headphones`, `over-ear headphones`, `on-ear headphones`), so a model answer such as "wireless earbuds" still matches. The offline router accepts numeric amounts and spelled-out whole-dollar limits up to ninety-nine, such as “under fifteen dollars.” [OpenAI model reference](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

## Run the audio demo

Copy `.env.example` to `.env` if needed, then set `OPENAI_API_KEY`. Leave `AGENT_LLM_MODEL` blank to use offline routing after transcription. `ASR_MODEL` defaults to `gpt-transcribe`.

Record a short English query such as “Recommend an eco-friendly stainless steel cleaner under fifteen dollars.” Save it as an uncompressed PCM WAV file named `query.wav`. For MP3, M4A, WebM, or another recording format, this optional FFmpeg command converts the file to a compatible WAV.

```bash
ffmpeg -i recording.m4a -ac 1 -ar 16000 -c:a pcm_s16le query.wav
```

```bash
python demo.py --audio query.wav
```

The module uploads consecutive fragments of up to 30 seconds to OpenAI, joins the text in order, and runs the completed transcript through the graph. Check that `user_query` contains the recorded request, `constraints.budget_usd` is `15`, and `plan.tools` contains `rag.search`. [OpenAI file transcription guide](https://developers.openai.com/api/docs/guides/speech-to-text)

## Python interface

```python
from agent import run_agent
from asr import run_audio, transcribe_audio

result = run_agent("Find Demo Aural headphones under $100")
voice_result = run_audio("query.wav")
```

Choose either `run_audio(path)` or `run_agent(transcribe_audio(path))` for a single recording. The returned dictionary has nine fields.

| Field | Meaning |
| --- | --- |
| `user_query` | Typed query or completed transcript |
| `intent` | `product_search` or `other` |
| `constraints` | Maximum `budget_usd`, `brand`, `category`, optional `product_type`, optional `connectivity` (`wireless` or `wired`), and the `eco_friendly` flag |
| `plan` | Ordered `tools` list and `reason`. The existing `tool` field is populated for single-tool requests and is null otherwise |
| `products` | Cited products that satisfy the constraints |
| `answer` | Recommendation text with citation markers such as `[P1]` |
| `citations` | Marker IDs linked to product IDs, source references, and originating tools |
| `comparisons` | Catalog ↔ web matches with both prices and conflict flags when both tools ran; empty otherwise |
| `execution_steps` | Ordered node trace with the selected tool and critic result |

### Connect the team's search tools

The LangGraph `StateGraph` runs Router → Planner → Tool Execution → Reconciler → Answerer → Critic. The planner defaults to `rag.search`, selects `web.search` for public or current information, and calls both when the request explicitly asks to use both sources. The tool node runs catalog search first and retains each source's price for comparison. When both tools ran, the reconciler matches catalog products to web listings (see [Catalog ↔ web reconciliation](#catalog--web-reconciliation-ragreconcilepy)), and the answer shows a matched pair on one line with both prices and citations. The critic checks the constraints, treating a requested category as matched at any level of a product's `category_path` and a requested `product_type` only against the product's own type, plus wireless or wired evidence in the title and features, drops catalog products whose matched live price exceeds the budget, and verifies that each recommendation has a source. For a request that asks for an eco-friendly option, the answer can cite a specific attribute such as a reported refill option. [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)

Wrap the team's MCP calls in synchronous Python functions of type `(query: str, constraints: Constraints) -> list[Product]`. The types live in `mock_tools.py`. Supply a stable `id`, `title`, `category`, USD `price_usd`, and `is_mock`. The graph also accepts the legacy `name` field and returns it alongside `title`. Set `is_mock=False` for real data and add `brand`, numeric `rating`, and `ingredients` as available. Cite a `source_url`, a stable `source` reference, or a `document_id`. The graph uses the first available source in that order.

Use `cleaning products` as the category for cleaners and supply a `product_type` such as `stainless-steel cleaner` when known. Set `eco_evidence` to a short, specific attribute supported by that record's source. Leave it empty when the source supplies no relevant evidence. Ingredient lists and product names alone do not establish that a product is environmentally friendly.

```python
from agent import build_graph

graph = build_graph({"rag.search": catalog_adapter, "web.search": web_adapter})
result = graph.invoke({"user_query": "Find speakers under $100"})
```

You can supply one adapter at a time. Any omitted tool uses its built-in mock. `run_agent` and `demo.py` pick adapters from `RAG_BACKEND`: `auto` (default) uses the private catalog for `rag.search` when `data/index/` exists and `OPENAI_API_KEY` is set, `catalog` always uses it, and `mock` always uses the fictional catalog. `web.search` stays on its mock until the MCP web tool is connected. The UI can display the resulting `answer` and `citations`. Text-to-speech is not built yet; when it is, it should read `answer`.

## Private product catalog (`rag.search`)

The catalog is built from the [Amazon Reviews 2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023) dataset, Beauty & Personal Care and Electronics categories. Build it in three steps from the project directory:

```bash
python -m rag.preprocess        # ~30 min: streams the dataset, writes data/processed/products.jsonl
python -m rag.index             # ~3 min, ~$0.05: embeds with OpenAI, writes data/index/
python -m rag.eval_retrieval    # writes data/eval/retrieval_report.md
```

**Skip the build with a shared copy.** `data/processed/` and `data/index/` are gitignored (~155 MB together). Instead of rebuilding, download `catalog-data.zip` from the team's Applied GenAI Google Drive folder and unzip it in the project directory so that `data/processed/products.jsonl` and `data/index/` exist. Search still needs `OPENAI_API_KEY`, because each query is embedded. Without the data, set `RAG_BACKEND=mock` to use the fictional catalog.

**Preprocessing** (`rag/preprocess.py`) scans every metadata row and keeps the 2,500 most-reviewed priced products per category. Unpriced listings and service listings such as warranties are dropped. Each product gets up to 3 review snippets (verified purchases with the most helpful votes, from the first 5M review rows), a brand, the full category path, a package size and price per unit (fl oz, oz, or count, from product details or the title), ingredients when listed, and seller-stated eco evidence when the listing names a specific attribute such as refillable or recyclable packaging. Prices are dataset snapshot values, labeled in `price_source`, so use `web.search` for current prices.

**Indexing** (`rag/index.py`) embeds title + features + review snippets with `text-embedding-3-small` and stores vectors in Chroma with brand, price, price per unit, rating, category, and eco flags as metadata.

**Retrieval** (`rag/retriever.py`) is hybrid:
1. Dense vector search in Chroma with budget, brand, connectivity, and eco filters applied to the candidates.
2. BM25 keyword search over title, brand, category path, and features with the same filters, which catches exact model numbers.
3. Reciprocal rank fusion of both lists.
4. Category scope matched against every level of the Amazon category path, so `headphones` finds `Electronics > … > Over-Ear Headphones`. `product_type` is matched only against the product's own type (the path's leaf), because ancestors name sibling types: every headphone sits under `Headphones, Earbuds & Accessories`, which would otherwise make over-ear headphones match `earbud headphones`. `connectivity` requires `wireless`/`Bluetooth` or `wired`/`3.5mm` evidence in the title or features; listings that offer both pass either.
5. Products below `RAG_MIN_SIMILARITY` (default 0.40) and near-duplicate listings are dropped, so off-topic requests return nothing instead of weak matches.

```python
from agent import build_graph
from rag.retriever import rag_search

graph = build_graph({"rag.search": rag_search})
```

Each result includes `similarity`, `retrieval` (mode and fused score), `category_path`, `price_per_unit`, and `review_snippets` alongside the standard product fields. Brand filters accept sub-brands, so `philips` matches `Philips Norelco`.

**Evaluation** (`rag/eval_retrieval.py`) runs 44 queries in `data/eval/retrieval_queries.jsonl`: 14 known-item queries (Hit@1, Hit@5, MRR), 24 category and constraint queries (Precision@5, constraint compliance), and 6 out-of-catalog queries that should return nothing. It compares dense, sparse, and hybrid modes and sweeps the similarity threshold. A result is relevant when a term names its own product type or exactly names a level of its category path; an earlier subset match also credited accessories (a keyboard-and-mouse combo for "mice", a diffuser attachment for "hair dryers") via shared parents such as `Keyboards, Mice & Accessories`. The stricter check lowered hybrid Precision@5 from 0.90 to 0.89 on the original 42 queries; with two added earbud queries (wireless, wired), both at 1.00, it is 0.90.

Results at the default similarity threshold (0.40), from `data/eval/retrieval_report.md`:

| Mode | Hit@1 | Hit@5 | MRR | Precision@5 | Constraint compliance | Negatives rejected |
| --- | --- | --- | --- | --- | --- | --- |
| dense | 0.64 | 1.00 | 0.81 | 0.86 | 1.00 | 4/6 |
| sparse | 0.86 | 0.93 | 0.89 | 0.87 | 1.00 | 4/6 |
| **hybrid (used by the agent)** | 0.71 | 0.93 | 0.82 | 0.90 | 1.00 | 4/6 |

Hybrid has the best Precision@5; keyword-only (sparse) search ranks the exact known item first more often (Hit@1). The threshold and a few fixes were tuned on these same queries, so treat the numbers as optimistic.

### Catalog ↔ web reconciliation (`rag/reconcile.py`)

`reconcile(catalog, web, budget_usd)` pairs each catalog product with at most one web result and returns one comparison row per product. Signals, strongest first:

| Method | Rule | Confidence |
| --- | --- | --- |
| `asin` | The web result's Amazon URL contains the catalog ASIN | 1.0 |
| `model_number` | Titles share an identifier such as `MDR-ZX110AP`, `Charge 4`, `5th Gen`, or `No. 3` | 0.9 |
| `brand_title` | Compatible brands and ≥50% title-word overlap | 0.5–0.8 |

Listings are never merged when brands differ (sub-brands such as Philips / Philips Norelco are compatible), when both titles have model identifiers that do not overlap (`Charge 4` vs `Charge 5`), or when variant words or storage sizes differ (`AirPods` vs `AirPods Pro`, `32GB` vs `128GB`).

Each row carries both prices with their sources (`price.catalog_usd` from the 2023 snapshot, `price.live_usd` from the web URL), the difference, and `effective_price_usd`, which prefers the live price. Flags: `price_gap` (difference above 25%), `over_budget_at_live_price` (catalog price fits the budget, live price does not), `catalog_price_only`, `web_only`, and `fuzzy_match` (brand + title only).

The graph's reconciler node runs it whenever both tools ran and returns compact rows (`rag.reconcile.summarize`) in the `comparisons` output field.

`python -m rag.eval_reconcile` scores matching on 8 scenarios with 30 web listings in `data/eval/reconcile_scenarios.json`. Catalog products are real; the web listings are synthetic until the MCP web tool returns real results. The first run scored 28/30. Removing `4k` from the variant words fixed a missed SanDisk match, because "4K" in a long title is usually a spec rather than a model variant, so the current 29/30 reflects one round of tuning on this set. The remaining error matches "Echo Pop" to "Echo Dot (2nd Gen)", because the product-name words "Pop" and "Dot" are not compared.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The suite exercises single- and dual-tool routing, cleaning-product filters, citations, adapter metadata, critic correction, structured model parsing, WAV fragmentation, and transcript handoff. It uses local substitutes for model and transcription responses and requires no credentials.
