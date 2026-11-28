"""Run one explicit real voice query and save evidence; requires paid API access."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui_support import AssistantRuntime, demo_readiness, export_result, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--require-web", action="store_true")
    args = parser.parse_args()
    config = settings()
    if not config["openai"] or not config["catalog"] or (args.require_web and not config["serper"]):
        raise SystemExit("Configure the catalog and required API credentials first.")
    runner = AssistantRuntime(False)
    try:
        result = runner.run(audio_data=args.audio.read_bytes(), speech=True)
    except Exception as exc:
        # Never print raw provider response text or request headers.
        print(json.dumps({"completed": False, "error_type": type(exc).__name__,
                          "status_code": getattr(exc, "status_code", None),
                          "code": getattr(exc, "code", None)}))
        raise SystemExit(1)
    finally:
        runner.close()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "result.json").write_text(export_result(result), encoding="utf-8")
    if result.get("audio_bytes"):
        (args.out / "answer.mp3").write_bytes(result["audio_bytes"])
    checklist = demo_readiness(result)
    (args.out / "checklist.json").write_text(json.dumps(checklist, indent=2), encoding="utf-8")
    tools = [call["name"] for call in result.get("tool_calls", [])]
    completed = all(checklist.values()) if args.require_web else (
        checklist["Voice input"] and checklist["Real data"] and checklist["Cited products"]
        and checklist["Voice response ≤15s"] and tools == ["rag.search"]
    )
    print(json.dumps({"completed": completed, "transcript": result["user_query"],
                      "tools": tools, "products": len(result["products"]),
                      "citations": len(result["citations"]),
                      "tts_seconds": result.get("audio_duration_seconds"),
                      "speech_error": result.get("speech_error")}, ensure_ascii=False))
    if not completed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
