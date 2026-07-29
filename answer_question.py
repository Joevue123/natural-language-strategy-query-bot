"""Answers one natural-language question about the trade journal. Claude
chooses `query_trades`'s parameters (never raw SQL -- that's the whole
safety boundary), `db.py` executes the read, and Claude writes the final
answer from the results. Uses claude-opus-5 with the server-side refusal
fallback enabled by default, same convention as Project #41's `analyst.py`.
"""
from __future__ import annotations

import json

import anthropic

import db
import report_data

MODEL = "claude-opus-5"

client = anthropic.Anthropic()

QUERY_TRADES_TOOL = {
    "name": "query_trades",
    "description": (
        "Fetch closed trades from the trade journal matching optional filters. "
        "Use this to answer any question about trading performance -- P&L, win "
        "rate, specific tickers, or date ranges. Always call this before answering."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "e.g. 'SPY' -- omit for all tickers"},
            "direction": {"type": "string", "enum": ["BULL", "BEAR"], "description": "omit for both"},
            "since": {"type": "string", "description": "YYYY-MM-DD (ET), inclusive -- omit for all history"},
            "until": {"type": "string", "description": "YYYY-MM-DD (ET), inclusive -- omit for today"},
        },
        "additionalProperties": False,
    },
}

SYSTEM_PROMPT = (
    "You answer questions about a trading account's performance by querying its trade "
    "journal via the query_trades tool. Always call the tool before answering -- never "
    "guess at numbers or invent figures. After you see the results, answer the user's "
    "question directly and specifically, citing the actual figures (P&L, win rate, "
    "trade count) rather than a vague summary. If the results are empty, say so plainly."
)


def _execute_tool(tool_input: dict) -> dict:
    trades = db.query_trades(
        ticker=tool_input.get("ticker"),
        direction=tool_input.get("direction"),
        since=tool_input.get("since"),
        until=tool_input.get("until"),
    )
    report = report_data.build_report(trades)
    return {
        "trade_count": report["trade_count"],
        "total_pnl": report["total_pnl"],
        "win_rate": report["win_rate"],
        "avg_r": report["avg_r"],
        "trades": trades,
    }


def answer_question(question: str, max_iterations: int = 3) -> str:
    messages = [{"role": "user", "content": question}]

    for i in range(max_iterations):
        request = dict(
            model=MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=[QUERY_TRADES_TOOL],
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium"},
            messages=messages,
        )
        if i == 0:
            # Force the first turn to ground itself in real data -- the whole
            # point of this bot is that it never answers from guesswork.
            request["tool_choice"] = {"type": "tool", "name": "query_trades"}

        try:
            response = client.beta.messages.create(**request)
        except anthropic.RateLimitError as e:
            return f"Rate limited -- try again shortly. ({e})"
        except anthropic.APIStatusError as e:
            return f"API error ({e.status_code}): {e.message}"
        except anthropic.APIConnectionError as e:
            return f"Connection error: {e}"

        if response.stop_reason == "refusal":
            return "I can't answer that one -- try rephrasing."

        messages.append({"role": "assistant", "content": response.content})

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            text = next((b.text for b in response.content if b.type == "text"), None)
            return text or "I wasn't able to come up with an answer for that."

        tool_results = [
            {
                "type": "tool_result",
                "tool_use_id": tool_use.id,
                "content": json.dumps(_execute_tool(tool_use.input), default=str),
            }
            for tool_use in tool_uses
        ]
        messages.append({"role": "user", "content": tool_results})

    return "I wasn't able to finish answering that -- try a narrower question."
