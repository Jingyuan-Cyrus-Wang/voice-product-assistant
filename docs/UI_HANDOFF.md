# Xiaoyan — Streamlit UI handoff

This UI connects Cyrus's LangGraph and ASR, Minhae's catalog/reconciler, and Qiqi/Betty's PR #2 MCP/TTS/guard integration. It calls `betty_integration.app.open_assistant`, rather than `demo.py`, because the original entry point still uses a mock web tool.

## Start the UI

Python 3.11 is the verified local interpreter. From the project root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
Copy-Item .env.example .env  # only if .env does not already exist
.\run_ui.ps1
```

If PowerShell blocks the script, run the Python command directly:

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

macOS/Linux:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-ui.txt
# Copy .env.example to .env only when no .env exists.
.venv/bin/python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Open http://127.0.0.1:8501. Localhost permits browser microphone recording. Use HTTPS if hosting remotely. The default binding is local only.

## Live configuration

Extract the team's `catalog-data.zip` so `data/processed/products.jsonl` and `data/index/` exist. The directory contains 5,000 priced products from Amazon Reviews 2023: Beauty & Personal Care and Electronics. The professor's clarification permits alternative datasets, including Amazon Reviews 2023.

Set these in the local `.env` (never commit it):

| Setting | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | Query embeddings, ASR, TTS, optional model router |
| `SERPER_API_KEY` | Real web shopping search |
| `AGENT_LLM_MODEL` | Blank for offline rules; `gpt-4.1-mini` reproduces the team's router configuration |
| `ASR_MODEL` | Team default `gpt-transcribe`; change to a transcription model available to your account if needed |
| `EMBEDDING_MODEL` | Must match the shared index (`text-embedding-3-small`) |
| `PROOFAGENT_GUARD` | `1` to enable runtime scans; `0` otherwise |
| `PROOFAGENT_NANO_API_KEY` | Required only for enabled runtime guard |

Restart Streamlit after configuration changes. The UI reports configuration presence, not provider authentication or remaining credits. A ProofAgent scorecard does not enable the runtime guard. The sidebar shows its actual state.

## Features and interface

- **Chat composer:** fixed at the bottom of the viewport; type up to 2,000 characters and press Enter or the send arrow. Prepared examples fill the composer before submission.
- **Record:** the microphone button in the bottom composer records 16 kHz WAV. Stop recording and send the audio.
- **Upload:** use the + attachment button in the bottom composer for uncompressed PCM WAV up to 20 MB; malformed, empty and truncated WAVs are rejected before ASR. Convert other formats with `ffmpeg -i input.m4a -ac 1 -ar 16000 -c:a pcm_s16le query.wav`.
- **Answer:** the full grounded response appears near the top as an assistant message, with a scrollable answer area for long responses.
- **Transcript:** displays the `user_query` returned by the integrated assistant. Guard-blocked input is withheld.
- **Workflow:** completed node trace, extracted constraints, plan, MCP requests and tool evidence. The log is not streamed during execution.
- **Products:** source-specific price/rating/ingredients, document IDs and merchant links. Missing attributes remain blank.
- **Reconciliation:** preserves both prices, source references, match method/confidence and flags. Unmatched sources stay separate; conflict rows may remain as evidence after the critic rejects a recommendation.
- **Citations:** associates `[P1]` markers with product IDs, private document IDs and live links.
- **Voice:** MP3 playback, actual measured duration, spoken transcript and download. Failed TTS preserves the grounded text; generate voice again without another search. Audio is explicitly AI generated.
- **Evaluation:** actual current-run checklist plus the separately labeled PR #2 scorecard, failure analysis and synthetic voice evidence. No new ProofAgent score is claimed.
- **Evidence export:** current run as JSON; audio downloaded separately. Exports include request and tool evidence, so review before sharing.

The locked cached runtime keeps MCP sessions and their TTL cache alive across reruns. Each result stays in its own Streamlit session state. Switching sample/live mode clears the previous result. Temporary WAVs are removed after ASR. Subprocesses close at process exit. MCP writes query/tool audit records into `.betty-run/`, which is ignored by Git.

## Offline rehearsal

Choose **Offline sample**, click **Compare online**, then send the prefilled message. The real stdio MCP transport and graph run against explicitly fictional fixtures. The pair is Demo Audio X100 earbuds at a catalog price of $59 and a sample web price of $79. The UI should show two citations and a price-gap flag. No paid router call is made in fixture mode even if a model is configured. ASR and TTS still require OpenAI if used in this mode.

## Demonstration for Sissy (about 90 seconds of the ≤7-minute team demo)

1. Select **Live catalog + web** and show readiness plus runtime guard state. Enable **Spoken answer**.
2. Use the microphone in the bottom composer and say: “Compare our catalog and online prices for wireless earbuds under one hundred dollars.” Stop recording and send. For a repeatable backup, attach a WAV using the + button with the same spoken request.
3. Show the returned transcript and extracted $100 budget. Confirm `rag.search` and `web.search` actually ran, and disclose any provider-unavailable message.
4. Show catalog and web prices with provenance. If no same-model match was verified, say so explicitly. Do not turn separate recommendations into a claim of price savings.
5. Open Sources & citations and show one private document ID and one web link. Play the generated spoken summary; the duration should be ≤15 seconds.
6. Download this run's JSON and MP3 as presentation evidence. The checklist should show voice input, real data, both tools, cited products and a short spoken response.
7. Briefly show Evaluation evidence: behavioral axis 99.5%, readiness 79.7/100, GOLD, with the judge's score-bias warning and HIGH mixed-request refusal finding. The report headline rounds to 100%; avoid presenting this as perfect system reliability.

Backup prompts: “Find wireless earbuds under $100 in our catalog only.” and “Find a face moisturizer under $25 in our catalog only.” They demonstrate both catalog categories. Use the offline sample only as a clearly announced rehearsal fallback; it cannot satisfy the real-web deliverable.

## Source integration provenance

Base: main commit `5137996`. PR #2 head: `70a51d6` (`betty/voice-assistant-handoff`). That PR stores the implementation inside `Betty-Voice-Assistant-Integration.zip`, not as importable source directories. This checkout unpacks `betty_integration/` and uses the ZIP's updated `agent.py` (source restrictions, prompt guard instructions and no-match disclosure). The v2 changes were already present in the ZIP; the separate patch was not applied twice.

UI-specific extension: `build_graph(..., route_query=...)` lets fixtures use the offline router without mutating process-wide model configuration. The integration's contract test double was updated for that optional argument. The retriever test releases its temporary native Chroma system before deleting files on Windows.

Windows live-server fix: the default catalog's NumPy/Chroma dependencies are imported before starting the MCP event loop. Lazy native initialization inside the first catalog tool call hung during live acceptance; preloading restored real retrieval without changing search results or tool schemas. Custom catalog adapters and fixture mode retain their existing startup path.

## Scope and limitations

The catalog is a historical snapshot and is not a live stock feed. Serper returns indexed shopping listings; seller prices, sizes and availability can change. Approximate matching can be wrong and requires manual review. Offline rules recognize a limited English vocabulary. These are independent shopping requests, not conversational memory. The team voice evidence used synthetic inputs. The UI checklist checks pipeline completion, not ASR accuracy, playback quality, factual grounding or product identity. Runtime scans require a separate key and can block on service failure. Final live UI acceptance must be recorded on the configured machine.

## Verify

```powershell
.\.venv\Scripts\python.exe -m betty_integration.preflight --fixture
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m unittest betty_integration.test_integration -v
```

Use `docs/UI_VERIFICATION.md` for the actual local test results and remaining live checks. The UI adds no generative prompt; it displays the integrated output. See `prompts/README.md` for prompt disclosure.

To record the actual configured voice run outside the browser:

```powershell
.\.venv\Scripts\python.exe scripts/verify_ui_live.py --audio query.wav --out .ui-run/live-demo --require-web
```

This deliberately makes real API requests and saves the current JSON/checklist/MP3, not reused fixture evidence. Supply a WAV that explicitly asks for catalog and online comparison. `python scripts/package_ui.py` builds a local handoff ZIP from Git-visible source files while excluding credentials, downloaded catalog data and private run artifacts. The Windows lockfile captures the verified dependency versions; `requirements-ui.txt` remains the cross-platform installer.
