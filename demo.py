"""Run the voice product assistant from a terminal."""

import argparse
import json

from agent import run_agent
from asr import run_audio


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("query", nargs="?", help="Product search query")
    inputs.add_argument("--audio", metavar="WAV", help="Recorded English speech")
    args = parser.parse_args()

    try:
        result = run_audio(args.audio) if args.audio is not None else run_agent(args.query)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
