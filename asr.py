"""Transcribe an English PCM WAV recording in separate file uploads."""

import io
import os
import wave
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from agent import run_agent

_FRAGMENT_SECONDS = 30
# Leave space for the WAV header and stay below OpenAI's 25 MB file limit.
_MAX_PCM_BYTES = 24_000_000


def transcribe_audio(file_path: str) -> str:
    """Transcribe WAV fragments in order and return one transcript."""
    path = Path(file_path)
    with path.open("rb") as recording:
        try:
            audio = wave.open(recording, "rb")
        except (wave.Error, EOFError) as exc:
            raise ValueError("Expected an uncompressed PCM WAV recording.") from exc

        with audio:
            if audio.getnframes() == 0:
                raise ValueError("The WAV recording has no audio frames.")
            frame_size = audio.getnchannels() * audio.getsampwidth()
            frames_per_fragment = min(
                audio.getframerate() * _FRAGMENT_SECONDS,
                _MAX_PCM_BYTES // frame_size,
            )
            load_dotenv()
            if not os.getenv("OPENAI_API_KEY", "").strip():
                raise ValueError("Set OPENAI_API_KEY to transcribe audio.")
            model = os.getenv("ASR_MODEL", "").strip() or "gpt-transcribe"
            language_hint = {"languages": ["en"]} if model.startswith("gpt-transcribe") else {"language": "en"}

            fragments = []
            with OpenAI(base_url="https://api.openai.com/v1") as client:
                for index, offset in enumerate(
                    range(0, audio.getnframes(), frames_per_fragment), start=1
                ):
                    frame_count = min(frames_per_fragment, audio.getnframes() - offset)
                    frames = audio.readframes(frame_count)
                    if len(frames) != frame_count * frame_size:
                        raise ValueError("The WAV recording ends before its declared length.")

                    buffer = io.BytesIO()
                    with wave.open(buffer, "wb") as fragment:
                        fragment.setnchannels(audio.getnchannels())
                        fragment.setsampwidth(audio.getsampwidth())
                        fragment.setframerate(audio.getframerate())
                        fragment.writeframes(frames)
                    response = client.audio.transcriptions.create(
                        model=model,
                        file=(f"fragment-{index:03}.wav", buffer.getvalue(), "audio/wav"),
                        **language_hint,
                    )
                    fragments.append(response.text.strip())

    transcript = " ".join(filter(None, fragments))
    if not transcript:
        raise ValueError("Transcription returned no text. Try a recording with audible speech.")
    return transcript


def run_audio(file_path: str) -> dict:
    """Send the assembled transcript through the same workflow as typed queries."""
    return run_agent(transcribe_audio(file_path))
