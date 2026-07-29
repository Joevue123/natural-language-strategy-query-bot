"""Long-polls Telegram's getUpdates endpoint and answers each incoming
message by querying the trade journal through answer_question(). Raw HTTP
against the Bot API via `requests`, same convention as this portfolio's
existing Telegram alert senders (Projects #29, #34, #38) -- no
python-telegram-bot dependency needed for a single command-less Q&A bot.
"""
from __future__ import annotations

import os

import requests

from answer_question import answer_question

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
API_BASE = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

# If set, only these chat IDs get answered -- otherwise ANYONE who messages
# the bot can query live trading P&L. Leaving this empty is a real exposure,
# not just a default; see the README's "Not in scope" note.
ALLOWED_CHAT_IDS = {int(x) for x in os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "").split(",") if x.strip()}


def _get_updates(offset: int | None, timeout: int = 30) -> list[dict]:
    params = {"timeout": timeout}
    if offset is not None:
        params["offset"] = offset
    response = requests.get(f"{API_BASE}/getUpdates", params=params, timeout=timeout + 10)
    response.raise_for_status()
    return response.json()["result"]


def _send_message(chat_id: int, text: str) -> None:
    requests.post(f"{API_BASE}/sendMessage", data={"chat_id": chat_id, "text": text}, timeout=10)


def _handle_message(chat_id: int, text: str) -> None:
    try:
        answer = answer_question(text)
    except Exception as e:
        answer = f"Sorry, something went wrong answering that: {e}"
    _send_message(chat_id, answer)


def _process_updates(updates: list[dict], offset: int | None) -> int | None:
    """Handles every message-bearing update, returns the next offset to
    poll from. Non-message updates (edited messages, channel posts) and
    messages from chats outside ALLOWED_CHAT_IDS (when set) are skipped.
    """
    for update in updates:
        offset = update["update_id"] + 1
        message = update.get("message")
        if not message or "text" not in message:
            continue
        chat_id = message["chat"]["id"]
        if ALLOWED_CHAT_IDS and chat_id not in ALLOWED_CHAT_IDS:
            continue
        _handle_message(chat_id, message["text"])
    return offset


def run_forever(poll_timeout: int = 30) -> None:
    offset = None
    print("Telegram bot started -- long-polling for messages")
    while True:
        updates = _get_updates(offset, timeout=poll_timeout)
        offset = _process_updates(updates, offset)


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    run_forever()
