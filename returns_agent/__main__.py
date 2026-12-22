"""Command line entry point: python -m returns_agent "your message"."""

import argparse
import json
import sys
from pathlib import Path

import anthropic

from .agent import handle_message
from .db import connect, seed

DB_PATH = Path("store.db")


def main():
    parser = argparse.ArgumentParser(prog="returns_agent", description="Returns and exchange agent")
    parser.add_argument("message", nargs="?", help="the customer's message")
    parser.add_argument("--reset", action="store_true", help="rebuild the sample database")
    args = parser.parse_args()

    needs_seed = args.reset or not DB_PATH.exists()
    conn = connect(DB_PATH)
    if needs_seed:
        seed(conn)

    message = args.message or input("Customer: ").strip()
    if not message:
        sys.exit("No message given.")

    try:
        result = handle_message(message, conn, anthropic.Anthropic())
    except (anthropic.AuthenticationError, TypeError) as error:
        # The SDK raises TypeError when it finds no credentials at all.
        if isinstance(error, TypeError) and "authentication" not in str(error):
            raise
        sys.exit("No working Claude credentials. Set ANTHROPIC_API_KEY or run `ant auth login`.")
    except anthropic.APIError as error:
        sys.exit(f"Claude API error: {error}")

    print(f"\nAgent: {result.reply}\n")
    print(json.dumps(result.summary, indent=2))


if __name__ == "__main__":
    main()
