"""Presentation helpers and a persistent, locked MCP connection for Streamlit."""

import atexit
import io
import json
import os
import tempfile
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
MAX_AUDIO_BYTES = 20 * 1024 * 1024


def settings():
    load_dotenv(ROOT / ".env", override=True)
    return {
        "openai": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        "serper": bool(os.getenv("SERPER_API_KEY", "").strip()),
        "guard": os.getenv("PROOFAGENT_GUARD") == "1",
        "guard_key": bool(os.getenv("PROOFAGENT_NANO_API_KEY", "").strip()),
        "catalog": Path(os.getenv("RAG_PRODUCTS_PATH") or ROOT / "data/processed/products.jsonl").is_file()
                   and Path(os.getenv("RAG_INDEX_DIR") or ROOT / "data/index").is_dir(),
    }


def safe_url(value):
    if not isinstance(value, str):
        return None
    parsed = urlsplit(value)
    if parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username and not parsed.password:
        return value
    return None


def product_rows(result):
    return [{
        "Product": p.get("title") or p.get("name"),
        "Brand": p.get("brand"), "USD": p.get("price_usd"), "Rating": p.get("rating"),
        "Source": "Web listing" if p.get("search_tool") == "web.search" else "Catalog snapshot",
        "Document ID": p.get("document_id"),
        "Ingredients": ", ".join(p["ingredients"]) if isinstance(p.get("ingredients"), list) else p.get("ingredients"),
        "Link": safe_url(p.get("source_url")),
    } for p in result.get("products", [])]


def comparison_rows(result):
    return [{
        "Product": c.get("title"), "Catalog USD": c.get("price_catalog_usd"),
        "Web USD": c.get("price_live_usd"), "Difference USD": c.get("price_difference_usd"),
        "Match": c.get("match_method") or "Unmatched", "Confidence": c.get("match_confidence"),
        "Within budget": c.get("within_budget"), "Flags": ", ".join(c.get("flags", [])),
        "Catalog source": c.get("price_catalog_source"), "Web source": safe_url(c.get("price_live_source")),
    } for c in result.get("comparisons", [])]


def validate_wav(data):
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise ValueError("Use a non-empty PCM WAV file of 20 MB or less.")
    try:
        with wave.open(io.BytesIO(data), "rb") as recording:
            if recording.getcomptype() != "NONE" or recording.getnframes() == 0:
                raise ValueError("Record audible speech in an uncompressed PCM WAV file.")
            if recording.getnchannels() > 2 or recording.getsampwidth() not in (1, 2, 3, 4):
                raise ValueError("Use mono or stereo PCM WAV audio.")
            expected = recording.getnframes() * recording.getnchannels() * recording.getsampwidth()
            if len(recording.readframes(recording.getnframes())) != expected:
                raise ValueError("This WAV file is truncated. Upload a complete recording.")
            return recording.getnframes() / recording.getframerate()
    except (wave.Error, EOFError) as exc:
        raise ValueError("Only uncompressed PCM WAV is supported. Convert MP3/M4A to WAV first.") from exc


def audio_duration(data):
    from mutagen.mp3 import MP3
    return round(MP3(io.BytesIO(data)).info.length, 3)


def export_result(result):
    """Audio downloads are separate; never serialize binary audio or configuration."""
    return json.dumps({k: v for k, v in result.items() if k != "audio_bytes"}, ensure_ascii=False, indent=2)


def friendly_error(exc):
    """Translate actionable provider failures without displaying response bodies."""
    if getattr(exc, "code", None) in {"credit_balance_exhausted", "insufficient_quota"}:
        return "Your OpenAI API credits are unavailable or exhausted. Check API billing, then retry."
    if getattr(exc, "status_code", None) == 401:
        return "API authentication failed. Check the service credentials in your local configuration."
    if getattr(exc, "status_code", None) == 429:
        return "A provider is rate limited. Wait briefly and retry, or check your API quota."
    return "The assistant could not finish this request. Check local service configuration and connectivity, then retry. No sample results were substituted."


class AssistantRuntime:
    """One connection per mode; serialize calls and release subprocesses at shutdown."""

    def __init__(self, fixture):
        from betty_integration.app import open_assistant
        self.lock = threading.Lock()
        self.context = open_assistant(fixture=fixture)
        self.assistant = self.context.__enter__()
        self.closed = False
        atexit.register(self.close)

    def close(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.context.__exit__(None, None, None)

    def run(self, *, query=None, audio_data=None, speech=False):
        with self.lock:
            started = time.monotonic()
            if audio_data is not None:
                validate_wav(audio_data)
                # Close before handing the path to the ASR reader (required on Windows).
                with tempfile.TemporaryDirectory(prefix="voice-query-") as directory:
                    path = Path(directory) / "query.wav"
                    path.write_bytes(audio_data)
                    result = self.assistant.run(audio=path, speech=False)
                result["input_kind"] = "voice"
            else:
                result = self.assistant.run(query=query, speech=False)
                result["input_kind"] = "text"
            result["completed_at"] = datetime.now(timezone.utc).isoformat()
            result["elapsed_seconds"] = round(time.monotonic() - started, 2)
            if speech:
                self._speak(result)
            return result

    @staticmethod
    def _speak(result):
        from betty_integration.speech import synthesize
        try:
            speech_text, audio_bytes = synthesize(result)
            duration = audio_duration(audio_bytes)
            result.update(speech_text=speech_text, audio_bytes=audio_bytes, audio_duration_seconds=duration)
            result.pop("speech_error", None)
        except Exception:
            # Preserve the grounded text if TTS fails; provider messages may contain secrets.
            result["speech_error"] = "Voice output is unavailable. Your text results are ready; try voice output again."


def demo_readiness(result):
    calls = {c["name"] for c in result.get("tool_calls", []) if not c.get("error")}
    return {
        "Voice input": result.get("input_kind") == "voice",
        "Real data": result.get("data_mode") == "live",
        "Private + web tools": {"rag.search", "web.search"} <= calls,
        "Cited products": bool(result.get("products") and result.get("citations")),
        "Voice response ≤15s": bool(result.get("audio_bytes")) and result.get("audio_duration_seconds", 999) <= 15,
    }
