# Voice Product Assistant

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

On Windows PowerShell, use `py -3.11 -m venv .venv` and `.\.venv\Scripts\Activate.ps1`. Each command prints JSON. The headphones query uses `rag.search`, and the laptop query uses `web.search`. The third query returns one catalog cleaner priced at a fictional $12 and cites its refill information. The comparison uses both tools and adds a fictional $14 cleaner from the web results. Check `plan.tools`, `answer`, and `citations` to see which sources were used.

### Optional LLM routing

Copy `.env.example` to `.env` and set `OPENAI_API_KEY`. Set `AGENT_LLM_MODEL` to a Chat Completions model that supports structured outputs, such as `gpt-5.4-mini`. Use `AGENT_LLM_BASE_URL` for an OpenAI-compatible text endpoint. The router uses the model to classify intent and extract constraints. A blank `AGENT_LLM_MODEL` enables the offline rules-based router for headphones, laptops, speakers, household cleaning products, a small set of brand names, and USD budgets. The offline router accepts numeric amounts and spelled-out whole-dollar limits up to ninety-nine, such as “under fifteen dollars.” [OpenAI model reference](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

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

Choose either `run_audio(path)` or `run_agent(transcribe_audio(path))` for a single recording. The returned dictionary has eight fields.

| Field | Meaning |
| --- | --- |
| `user_query` | Typed query or completed transcript |
| `intent` | `product_search` or `other` |
| `constraints` | Maximum `budget_usd`, `brand`, `category`, optional `product_type`, and the `eco_friendly` flag |
| `plan` | Ordered `tools` list and `reason`. The existing `tool` field is populated for single-tool requests and is null otherwise |
| `products` | Cited products that satisfy the constraints |
| `answer` | Recommendation text with citation markers such as `[P1]` |
| `citations` | Marker IDs linked to product IDs, source references, and originating tools |
| `execution_steps` | Ordered node trace with the selected tool and critic result |

### Connect the team's search tools

The LangGraph `StateGraph` runs Router → Planner → Tool Execution → Answerer → Critic. The planner defaults to `rag.search`, selects `web.search` for public or current information, and calls both when the request explicitly asks to use both sources. The tool node runs catalog search first and retains each source's price for comparison. The critic checks the constraints and verifies that each recommendation has a source. For a request that asks for an eco-friendly option, the answer can cite a specific attribute such as a reported refill option. [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)

Wrap the team's MCP calls in synchronous Python functions of type `(query: str, constraints: Constraints) -> list[Product]`. The types live in `mock_tools.py`. Supply a stable `id`, `title`, `category`, USD `price_usd`, and `is_mock`. The graph also accepts the legacy `name` field and returns it alongside `title`. Set `is_mock=False` for real data and add `brand`, numeric `rating`, and `ingredients` as available. Cite a `source_url`, a stable `source` reference, or a `document_id`. The graph uses the first available source in that order.

Use `cleaning products` as the category for cleaners and supply a `product_type` such as `stainless-steel cleaner` when known. Set `eco_evidence` to a short, specific attribute supported by that record's source. Leave it empty when the source supplies no relevant evidence. Ingredient lists and product names alone do not establish that a product is environmentally friendly.

```python
from agent import build_graph

graph = build_graph({"rag.search": catalog_adapter, "web.search": web_adapter})
result = graph.invoke({"user_query": "Find speakers under $100"})
```

You can supply one adapter at a time. Any omitted tool uses its built-in mock. The UI can display the resulting `answer` and `citations`, and pass `answer` to the team's TTS function.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The suite exercises single- and dual-tool routing, cleaning-product filters, citations, adapter metadata, critic correction, structured model parsing, WAV fragmentation, and transcript handoff. It uses local substitutes for model and transcription responses and requires no credentials.
