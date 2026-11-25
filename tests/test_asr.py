import io
import os
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from asr import run_audio, transcribe_audio


class AudioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "recording.wav"
        env = patch.dict(os.environ, {
            "OPENAI_API_KEY": "test-key",
            "ASR_MODEL": "gpt-transcribe",
            "AGENT_LLM_MODEL": "",
            "RAG_BACKEND": "mock",
        })
        env.start()
        self.addCleanup(env.stop)

    def write_wav(self, frames: bytes):
        with wave.open(str(self.path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(frames)

    @patch("asr.OpenAI")
    def test_fragment_order_and_graph_handoff(self, openai):
        fragment_frames = 30 * 8000
        first = b"\x01\x00" * fragment_frames
        second = b"\x02\x00" * 8000
        self.write_wav(first + second)

        create = openai.return_value.__enter__.return_value.audio.transcriptions.create
        create.side_effect = [
            SimpleNamespace(text=" Recommend Demo Aural headphones "),
            SimpleNamespace(text="under 100 dollars."),
        ]

        result = run_audio(str(self.path))

        self.assertEqual(result["user_query"], "Recommend Demo Aural headphones under 100 dollars.")
        self.assertEqual(result["constraints"]["budget_usd"], 100)
        self.assertEqual([product["id"] for product in result["products"]], ["demo-101"])
        self.assertEqual(create.call_count, 2)
        for index, (call, frames) in enumerate(zip(create.call_args_list, (first, second)), 1):
            self.assertEqual(call.kwargs["languages"], ["en"])
            self.assertEqual(call.kwargs["model"], "gpt-transcribe")
            name, data, mime = call.kwargs["file"]
            self.assertEqual(name, f"fragment-{index:03}.wav")
            self.assertEqual(mime, "audio/wav")
            with wave.open(io.BytesIO(data), "rb") as fragment:
                self.assertEqual(fragment.getframerate(), 8000)
                self.assertEqual(fragment.readframes(fragment.getnframes()), frames)

    @patch("asr.OpenAI")
    def test_single_fragment_transcript(self, openai):
        self.write_wav(b"\x00\x00" * 8000)
        create = openai.return_value.__enter__.return_value.audio.transcriptions.create
        create.return_value = SimpleNamespace(text="  Find speakers. ")
        with patch.dict(os.environ, {"ASR_MODEL": "whisper-1"}):
            self.assertEqual(transcribe_audio(str(self.path)), "Find speakers.")
        create.assert_called_once()
        self.assertEqual(create.call_args.kwargs["language"], "en")

    @patch("asr.OpenAI")
    def test_transcribed_cleaner_comparison_uses_both_tools(self, openai):
        self.write_wav(b"\x00\x00" * 8000)
        create = openai.return_value.__enter__.return_value.audio.transcriptions.create
        query = "Compare our catalog and web prices for an eco-friendly stainless steel cleaner under fifteen dollars."
        create.return_value = SimpleNamespace(text=query)

        result = run_audio(str(self.path))

        self.assertEqual(result["user_query"], query)
        self.assertEqual(result["constraints"]["budget_usd"], 15)
        self.assertEqual(result["plan"]["tools"], ["rag.search", "web.search"])
        self.assertEqual([p["id"] for p in result["products"]], ["demo-105", "demo-204"])
        self.assertEqual(result["execution_steps"][-1], "critic: passed")

    @patch("asr.OpenAI")
    def test_missing_invalid_and_empty_files_do_not_call_provider(self, openai):
        with self.assertRaises(FileNotFoundError):
            transcribe_audio(str(self.path))
        self.path.write_bytes(b"this is not audio")
        with self.assertRaisesRegex(ValueError, "PCM WAV"):
            transcribe_audio(str(self.path))
        self.write_wav(b"")
        with self.assertRaisesRegex(ValueError, "no audio frames"):
            transcribe_audio(str(self.path))
        openai.assert_not_called()

    @patch("asr.OpenAI")
    def test_empty_transcript_is_rejected(self, openai):
        self.write_wav(b"\x00\x00" * 8000)
        create = openai.return_value.__enter__.return_value.audio.transcriptions.create
        create.return_value = SimpleNamespace(text=" ")
        with self.assertRaisesRegex(ValueError, "no text"):
            run_audio(str(self.path))


if __name__ == "__main__":
    unittest.main()
