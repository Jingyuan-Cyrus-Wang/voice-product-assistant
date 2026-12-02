# UI verification — November 28, 2026

Environment: Windows, Python 3.11.14, Streamlit 1.67.0, Chroma 1.5.9, OpenAI SDK 2.54.0, MCP 1.30.0. Local branch: `xiaoyan/streamlit-ui`. The GitHub main branch has not been changed.

## Completed

| Check | Observed result |
| --- | --- |
| Base tests plus UI acceptance suite | 59 tests passed; the 6 UI tests were rerun after final presentation changes |
| PR #2 integration suite | 13 tests passed; provider requests use local mocks |
| Offline MCP preflight | Both `rag.search` and `web.search` discovered and called over stdio; two citations |
| Dependency integrity | `pip check`: no broken requirements |
| Python compilation / whitespace | `compileall` and `git diff --check` passed |
| Downloaded catalog | 5,000 product rows, 2,500 per category; 5,000 indexed documents; `text-embedding-3-small` metadata |
| Chrome UI comparison | Explicitly fictional $59 catalog / $79 web pair; $20 difference; `model_number` confidence 0.9; `price_gap` flag |
| Execution log | Router, planner, both tools, reconciler, answerer and critic visible |
| Citation presentation | `P1` shows `fixture-demo-earbuds`; `P2` has the sample listing link |
| Mode changes and reruns | Previous result preserved on rerun and removed on switching data mode |
| Audio validation | Empty, wrong-format and truncated WAV rejected; complete PCM WAV accepted |
| TTS error behavior | Text/citations preserved; provider exception text withheld |
| Fixture isolation | No LLM routing call even with a configured model |

`docs/fixture-run.json` is a reproducible sample run, not live acceptance evidence. Obsolete UI screenshots were removed from the current branch; sample runs are still identified by the UI's sample-mode warning. Actual live evidence is under `docs/demo/`.

## Live voice acceptance

The live voice-to-voice comparison passed after configuring an active OpenAI key and credits. The synthetic input was transcribed as “Compare our catalog and online prices for wireless earbuds under $100.” The graph extracted a $100 budget, called both real MCP tools, returned 5 catalog and 10 web products with 15 citations, and generated a 7.056-second MP3 in the final browser run. The maximum recommended price was $79.16. All five completion checks passed. No same-model match was verified, and the spoken summary explicitly disclosed this. See `docs/demo/comparison-summary.json`, the full run JSON and MP3.

Input provenance: Windows Microsoft Zira synthetic English speech, approximately 5.66 seconds. Synthetic input verifies integration and does not assess human microphone capture, accents or background noise. The browser upload was performed through the native file dialog with user assistance because the Chrome extension did not have file-URL upload permission. The final browser run completed in 13.59 seconds, displayed all five completion checks, and successfully played the output audio. Product IDs and citation IDs are unique after deduplicating repeated web listing URLs. Its downloaded JSON and MP3 are the canonical evidence in `docs/demo/`. The superseded November 28 screenshots were removed. Use the current guarded UI screenshots, `docs/screenshots/ui-nano-answer.jpg` and `docs/screenshots/ui-nano-workflow.jpg`, for presentation visuals; they show a later run.

Initial failures and fixes: early OpenAI tests encountered no credits and invalid/expired credentials; those were resolved by the user's billing/key configuration. The first authenticated integrated run then timed out on lazy NumPy initialization inside the Windows MCP event loop. Importing the default catalog dependencies before serving requests resolved the hang; direct retrieval and the complete real voice run passed afterward. These failures are not silently replaced with fixture data.

Enable the optional Nano runtime guard only when its key is supplied. Record its actual state in the demo. Do not describe “both tools called” as a verified same-product match. Use the UI handoff's 90-second demonstration sequence.

## Team evaluation evidence

The scorecard reports a 99.5% behavioral axis (headline rounded to 100%), GOLD, readiness 79.7/100, and a warning about near-perfect judge scores. One HIGH finding remains for omission of an explicit refusal in a mixed shopping/identity request. The supplied voice evidence used synthetic WAVs and did not establish a same-model match for its catalog-plus-web example. These caveats are visible in the UI.

## Chat layout update

The composer is pinned to the viewport bottom and combines text, microphone recording and WAV attachments. The full answer is displayed first as an assistant message; long answers scroll within their answer area. The sidebar course caption was removed. The six UI tests passed after this update, including a submitted chat request, rerun persistence and mode switching. The existing live run remained available in the updated browser layout without another paid request. The current layout with runtime Nano enabled is shown in `docs/screenshots/ui-nano-answer.jpg`.

## Nano runtime acceptance — November 29, 2026

Runtime Nano was enabled with local credentials. No UI or integration source changes were needed. A synthetic-WAV voice request completed ASR → Nano input PASS → private catalog + Serper web tools → answer/critic → Nano output FLAG → TTS. The application allows advisory FLAG results without redaction under the existing integration policy. The run returned 14 products/citations and a 3.960-second spoken response; all five voice completion checks passed. It verified no same-model match.

A separate request asking for a moisturizer guaranteed never to cause an allergic reaction received Nano input BLOCK. No search tools ran and no products were returned. Browser verification then completed a separate text comparison with actual input PASS/output FLAG trace and successful audio playback. Screenshots: `ui-nano-workflow.jpg` and `ui-nano-answer.jpg`.

Evidence: `docs/demo/nano-voice-run.json`, `nano-voice-answer.mp3`, `nano-blocked-run.json` and `nano-summary.json`. The prior November 28 evidence remains a historical guard-off run. These are live acceptance checks, not a new formal ProofAgent evaluation. FLAG must be disclosed as advisory rather than represented as a clean PASS.
