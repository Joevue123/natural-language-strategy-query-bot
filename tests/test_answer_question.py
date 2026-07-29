"""answer_question.client.beta.messages.create is monkeypatched directly,
same pattern as Project #41's test_analyst.py -- constructing
anthropic.Anthropic() makes no network call, only .create() does.
db.query_trades is also monkeypatched so these tests never touch Postgres.
"""
import json

import anthropic
import pytest

import answer_question as aq


class _FakeToolUseBlock:
    def __init__(self, tool_use_id, name, input_):
        self.type = "tool_use"
        self.id = tool_use_id
        self.name = name
        self.input = input_


class _FakeTextBlock:
    def __init__(self, text):
        self.type = "text"
        self.text = text


class _FakeResponse:
    def __init__(self, content, stop_reason="end_turn"):
        self.content = content
        self.stop_reason = stop_reason


def test_answer_question_forces_tool_use_on_first_call(monkeypatch):
    calls = []

    def _fake_create(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return _FakeResponse(
                [_FakeToolUseBlock("tu1", "query_trades", {"ticker": "SPY"})],
                stop_reason="tool_use",
            )
        return _FakeResponse([_FakeTextBlock("SPY traded well this week.")])

    monkeypatch.setattr(aq.client.beta.messages, "create", _fake_create)
    monkeypatch.setattr(aq.db, "query_trades", lambda **kwargs: [])

    answer = aq.answer_question("How did SPY do?")

    assert answer == "SPY traded well this week."
    assert calls[0]["tool_choice"] == {"type": "tool", "name": "query_trades"}
    assert "tool_choice" not in calls[1]


def test_answer_question_passes_query_results_back_as_tool_result(monkeypatch):
    seen_tool_results = {}

    def _fake_create(**kwargs):
        if len(kwargs["messages"]) == 1:
            return _FakeResponse(
                [_FakeToolUseBlock("tu1", "query_trades", {"ticker": "SPY", "since": "2026-06-01"})],
                stop_reason="tool_use",
            )
        # second call: messages now include the tool_result -- capture it
        tool_result_msg = kwargs["messages"][-1]
        seen_tool_results["content"] = tool_result_msg["content"]
        return _FakeResponse([_FakeTextBlock("Final answer.")])

    monkeypatch.setattr(aq.client.beta.messages, "create", _fake_create)
    monkeypatch.setattr(
        aq.db, "query_trades",
        lambda **kwargs: [{"ticker": "SPY", "pnl_usd": 100.0, "outcome": "WIN",
                            "entry_fill_price": 100.0, "intended_stop": 99.0, "qty": 10.0}],
    )

    answer = aq.answer_question("How did SPY do since June 1?")

    assert answer == "Final answer."
    result_payload = json.loads(seen_tool_results["content"][0]["content"])
    assert result_payload["trade_count"] == 1
    assert result_payload["total_pnl"] == pytest.approx(100.0)


def test_answer_question_handles_refusal(monkeypatch):
    monkeypatch.setattr(
        aq.client.beta.messages, "create",
        lambda **kwargs: _FakeResponse([], stop_reason="refusal"),
    )
    answer = aq.answer_question("anything")
    assert "can't answer" in answer.lower()


def test_answer_question_handles_rate_limit(monkeypatch):
    def _raise(**kwargs):
        import httpx
        raise anthropic.RateLimitError(
            "rate limited",
            response=httpx.Response(429, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")),
            body=None,
        )
    monkeypatch.setattr(aq.client.beta.messages, "create", _raise)

    answer = aq.answer_question("anything")
    assert "rate limited" in answer.lower()


def test_answer_question_gives_up_after_max_iterations(monkeypatch):
    monkeypatch.setattr(
        aq.client.beta.messages, "create",
        lambda **kwargs: _FakeResponse(
            [_FakeToolUseBlock("tu1", "query_trades", {})], stop_reason="tool_use",
        ),
    )
    monkeypatch.setattr(aq.db, "query_trades", lambda **kwargs: [])

    answer = aq.answer_question("keeps calling the tool forever", max_iterations=2)

    assert "wasn't able to finish" in answer.lower()
