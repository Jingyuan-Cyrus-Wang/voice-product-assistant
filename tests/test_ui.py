"""UI acceptance checks: offline flow, reruns, evidence and audio boundaries."""

import io
import json
import os
import unittest
import wave
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from ui_support import ROOT, AssistantRuntime, demo_readiness, export_result, friendly_error, safe_url, validate_wav


class UIHelpersTests(unittest.TestCase):
    def test_credit_error_is_actionable_without_provider_body(self):
        failure = RuntimeError("private-provider-body")
        failure.code = "credit_balance_exhausted"
        self.assertIn("API credits", friendly_error(failure))
        self.assertNotIn("private-provider-body", friendly_error(failure))

    def test_wav_validation_rejects_truncated_and_wrong_format(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\x00\x00" * 16000)
        self.assertEqual(validate_wav(buffer.getvalue()), 1.0)
        for invalid in (b"not wav", buffer.getvalue()[:-4], b""):
            with self.assertRaises(ValueError):
                validate_wav(invalid)

    def test_export_omits_audio_but_keeps_run_evidence(self):
        exported = json.loads(export_result({"audio_bytes": b"private audio", "user_query": "earbuds", "tool_calls": []}))
        self.assertNotIn("audio_bytes", exported)
        self.assertEqual(exported["user_query"], "earbuds")
        self.assertIsNone(safe_url("javascript:alert(1)"))
        self.assertIsNone(safe_url("https://secret@example.com/"))

    def test_tts_failure_preserves_text_and_citations(self):
        result = {"answer": "Grounded answer [P1]", "citations": [{"id": "P1"}]}
        with patch("betty_integration.speech.synthesize", side_effect=RuntimeError("secret-api-key")):
            AssistantRuntime._speak(result)
        self.assertEqual(result["answer"], "Grounded answer [P1]")
        self.assertNotIn("secret-api-key", result["speech_error"])
        self.assertEqual(len(result["citations"]), 1)

    def test_fixture_remains_offline_with_a_configured_model(self):
        from betty_integration.app import open_assistant
        with patch.dict(os.environ, {"AGENT_LLM_MODEL": "would-cost-money"}):
            with patch("agent._route_query", side_effect=AssertionError("LLM router called")):
                with open_assistant(fixture=True) as assistant:
                    result = assistant.run(query="Compare our catalog and online prices for wireless earbuds under $100.")
        self.assertEqual([c["name"] for c in result["tool_calls"]], ["rag.search", "web.search"])
        self.assertFalse(demo_readiness(result)["Real data"])
        self.assertTrue(all(p["is_mock"] for p in result["products"]))


class UIAcceptanceTests(unittest.TestCase):
    def test_sample_comparison_survives_rerun_and_clears_on_mode_change(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30).run()
        next(r for r in app.radio if r.label == "Search mode").set_value("Offline sample").run()
        speech_toggle = next(t for t in app.toggle if t.label == "Spoken answer")
        if not speech_toggle.disabled:
            speech_toggle.set_value(False).run()
        next(b for b in app.button if "Compare online" in b.label).click().run()
        app.chat_input[0].set_value("Compare our catalog and online prices for wireless earbuds under $100.").run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.session_state["result"]["data_mode"], "fixture")
        self.assertEqual(len(app.session_state["result"]["comparisons"]), 1)
        self.assertTrue(any("Agent workflow" in tab.label for tab in app.tabs))
        app.run()
        self.assertEqual(len(app.session_state["result"]["citations"]), 2)
        next(r for r in app.radio if r.label == "Search mode").set_value("Live catalog + web").run()
        self.assertNotIn("result", app.session_state)
        self.assertEqual(len(app.exception), 0)


if __name__ == "__main__":
    unittest.main()
