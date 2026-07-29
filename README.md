# Natural-Language Strategy Query Bot

Ad hoc questions about trading performance — "how did SPY do this week?", "what's my
win rate on BEAR trades since June?" — currently mean writing SQL by hand against
the trade journal. This is a Telegram bot that takes the question in plain English,
has Claude decide what to look up, runs that lookup against Postgres, and has Claude
write the answer from the real numbers it got back.

Reads the `trades` table owned by
[spx-scanner](https://github.com/Joevue123/spx-scanner) (Project #31) — this repo
never writes to it. Claude never gets a raw SQL connection: it can only call one
parameterized tool (`query_trades`), the same "one safe read, not free-form SQL"
boundary every DB-touching project in this portfolio keeps.

**Not in scope:** conversation memory across messages (every question is answered
statelessly — a follow-up like "what about last week?" won't remember the ticker
from the previous message) and enforcing which Telegram users may query the bot
beyond the optional `TELEGRAM_ALLOWED_CHAT_IDS` allowlist. **Leaving that env var
empty means anyone who messages the bot can pull live trading P&L** — set it before
running this anywhere the bot's username isn't already private.

## Setup

```bash
cp .env.example .env   # fill in DATABASE_URL, ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN,
                        # and TELEGRAM_ALLOWED_CHAT_IDS (see "Not in scope" above)
pip install -r requirements-dev.txt
```

## Usage

```bash
# Ad hoc, no Telegram connection needed
python ask.py "How did SPY trades do this week?"

# The actual bot -- long-polls Telegram for messages
docker build -t natural-language-strategy-query-bot .
docker run --rm --network spx-scanner_default --env-file .env natural-language-strategy-query-bot
```

```
$ python ask.py "What's my win rate on BEAR trades since 2026-06-01?"
Since June 1st, your BEAR trades are hitting a 61.5% win rate across 13 closed
trades, for a combined P&L of +$842.00. The average R-multiple of +0.71R suggests
wins are running roughly 2x the size of losses on this side...
```

## How it works

1. **`db.py`** — `query_trades(ticker=None, direction=None, since=None, until=None)`,
   the one flexible, parameterized read Claude is allowed to call. Same date-boundary
   convention as Project #29's/#35's/#41's `db.py`.
2. **`report_data.py`** — pure logic, identical formula to Project #35's, #19's, and
   #41's: P&L, win rate, and R-multiple (`compute_r_multiple`) from a set of trades.
3. **`answer_question.py`** — the actual Claude tool-use loop:
   - Turn 1 forces `tool_choice: {"type": "tool", "name": "query_trades"}` — the bot
     never answers without grounding itself in a real lookup first.
   - The tool's arguments (chosen by Claude from the question) run through
     `db.query_trades`, get summarized via `report_data.build_report`, and go back
     as a `tool_result`.
   - Claude either answers in text, or (for compound questions like "compare this
     week to last week") calls the tool again — bounded at `max_iterations` (default
     3) to avoid an unbounded loop.
   - Same `claude-opus-5` + server-side refusal fallback + exception-handling shape
     as Project #41's `analyst.py`.
4. **`telegram_bot.py`** — long-polls `getUpdates` and answers each message via
   `answer_question`, using raw HTTP against the Bot API (`requests`), same
   convention as this portfolio's existing Telegram alert senders (#29, #34, #38) —
   no `python-telegram-bot` dependency for a bot with no slash commands or buttons.
   `TELEGRAM_ALLOWED_CHAT_IDS`, when set, silently ignores messages from any other
   chat.
5. **`ask.py`** — CLI entrypoint for testing the query logic without a Telegram
   connection at all.

## Tests

```bash
pytest tests/ -v
```

- `test_report_data.py` — pure logic, no network/DB.
- `test_answer_question.py` — `client.beta.messages.create` and `db.query_trades`
  both monkeypatched (no real API key or Postgres needed): the forced tool call on
  turn 1, that query results are correctly passed back as a `tool_result`, the
  refusal case, a rate limit, and the `max_iterations` give-up case.
- `test_telegram_bot.py` — `_process_updates`/`_handle_message` unit-tested with
  `answer_question`/`_send_message` monkeypatched: offset advancement, skipping
  non-message updates (edited messages, etc.), the `ALLOWED_CHAT_IDS` filter, and
  that an exception while answering still sends a reply instead of going silent.
- `test_db.py` — seeds `trades` exactly as Project #31 defines it, against a real
  disposable Postgres at `DATABASE_URL` (point it at a disposable database, not
  production): ticker/direction/date-range filtering and excluding open trades.

## Notes

- `query_trades`'s `input_schema` sets `additionalProperties: false` — Claude can
  only supply the four named filters, never an arbitrary field that might slip
  through to the query.
- The forced tool call on turn 1 is deliberate, not just a default: it's what makes
  "the bot answers from the real trade journal, not from guessing" an actual
  guarantee rather than a system-prompt request the model could ignore.
