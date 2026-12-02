# Prompt disclosure map

The UI does not add an LLM prompt or rewrite the user's request. All important running prompts are disclosed in the following sources:

| Stage | Source | Behavior |
| --- | --- | --- |
| Router | `agent.py::ROUTER_SYSTEM_PROMPT`, `_route_query` | Full system instruction plus unmodified user query; structured `Route` output. Model selected through `AGENT_LLM_MODEL`. Explicit catalog-only restrictions are enforced in code. |
| Offline router | `agent.py::_offline_route` | Regex/rule logic; no model prompt. Always used by fixture mode. |
| Planner | `agent.py::_planner` | Deterministic tool-selection policy, no LLM prompt. |
| MCP tools | `betty_integration/server.py`, `search.py` | Disclosed schemas and normalized constraints; product search terms, not catalog records, are sent to Serper. |
| Answerer | `agent.py::_recommendations`, `_answerer` | Deterministic rendering of supplied product facts and citations, no LLM prompt. |
| Critic | `agent.py::_critic` | Deterministic budget, scope, grounding and comparison checks. |
| Runtime guard | `betty_integration/guard_server.py` | ProofAgent Nano input/output scan request, action mapping and masking behavior. |
| TTS | `betty_integration/speech.py::VOICE_INSTRUCTIONS`, `spoken_summary` | Exact speech instruction: “Speak clearly at a brisk conversational pace. Read prices naturally.” Spoken summary is built from the current grounded result. |
| ASR | `asr.py::transcribe_audio` | Configurable transcription model with English language hint; no additional custom ASR prompt. |
| Evaluation | `betty_integration/evaluate.py`, `scenarios.json`, `eval_controls/` | Role, goal, scenario guidance, pinned controls and judge settings. The harness also receives the router system prompt. |

There are no UI-specific few-shot examples sent to a model. Example buttons supply ordinary shopping requests through the same pipeline.
