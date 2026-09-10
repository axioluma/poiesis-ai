import argparse
import asyncio
import sys
from poiesis.interfaces.repl import TextREPL


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Poiesis - Personal Execution Assistant")
    parser.add_argument("--text", action="store_true", help="Launch interactive text REPL interface")
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logs and routing traces")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.text:
        repl = TextREPL(debug=args.debug)
        asyncio.run(repl.run())
        return

    print("Poiesis V0.1.0 initialized successfully.")
    print("Architecture: local-first, voice-first execution assistant.")
    print("Use '--text' to launch the interactive text console, or '--help' for options.")


if __name__ == "__main__":
    main()