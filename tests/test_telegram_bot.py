import telegram_bot as tb


def _update(update_id, chat_id=None, text=None, message=True):
    if not message:
        return {"update_id": update_id, "edited_message": {"chat": {"id": chat_id}, "text": text}}
    return {"update_id": update_id, "message": {"chat": {"id": chat_id}, "text": text}}


def test_process_updates_advances_offset_and_handles_each_message(monkeypatch):
    handled = []
    monkeypatch.setattr(tb, "_handle_message", lambda chat_id, text: handled.append((chat_id, text)))
    monkeypatch.setattr(tb, "ALLOWED_CHAT_IDS", set())

    updates = [_update(100, chat_id=1, text="hi"), _update(101, chat_id=2, text="how's SPY?")]
    next_offset = tb._process_updates(updates, offset=None)

    assert next_offset == 102
    assert handled == [(1, "hi"), (2, "how's SPY?")]


def test_process_updates_skips_updates_without_a_message(monkeypatch):
    handled = []
    monkeypatch.setattr(tb, "_handle_message", lambda chat_id, text: handled.append((chat_id, text)))
    monkeypatch.setattr(tb, "ALLOWED_CHAT_IDS", set())

    updates = [_update(100, chat_id=1, text="edited", message=False)]
    next_offset = tb._process_updates(updates, offset=None)

    assert next_offset == 101
    assert handled == []


def test_process_updates_respects_allowed_chat_ids(monkeypatch):
    handled = []
    monkeypatch.setattr(tb, "_handle_message", lambda chat_id, text: handled.append((chat_id, text)))
    monkeypatch.setattr(tb, "ALLOWED_CHAT_IDS", {1})

    updates = [_update(100, chat_id=1, text="allowed"), _update(101, chat_id=2, text="blocked")]
    tb._process_updates(updates, offset=None)

    assert handled == [(1, "allowed")]


def test_handle_message_sends_the_answer(monkeypatch):
    sent = []
    monkeypatch.setattr(tb, "answer_question", lambda q: f"answer to: {q}")
    monkeypatch.setattr(tb, "_send_message", lambda chat_id, text: sent.append((chat_id, text)))

    tb._handle_message(42, "how did SPY do?")

    assert sent == [(42, "answer to: how did SPY do?")]


def test_handle_message_sends_error_text_on_exception(monkeypatch):
    sent = []

    def _boom(q):
        raise RuntimeError("db down")

    monkeypatch.setattr(tb, "answer_question", _boom)
    monkeypatch.setattr(tb, "_send_message", lambda chat_id, text: sent.append((chat_id, text)))

    tb._handle_message(42, "how did SPY do?")

    assert len(sent) == 1
    assert "db down" in sent[0][1]
