#!/usr/bin/env python3
"""CLI entrypoint for ad-hoc testing without a Telegram connection.

    python ask.py "How did SPY trades do this week?"
    python ask.py "What's my win rate on BEAR trades since 2026-06-01?"
"""
import sys

from dotenv import load_dotenv

load_dotenv()

from answer_question import answer_question


def main():
    if len(sys.argv) < 2:
        print('Usage: python ask.py "<question>"')
        sys.exit(1)

    question = " ".join(sys.argv[1:])
    print(answer_question(question))


if __name__ == "__main__":
    main()
