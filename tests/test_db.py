from datetime import datetime, timezone

import psycopg2
import pytest

import db


@pytest.fixture(autouse=True)
def _clean_table():
    with psycopg2.connect(db.DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute(db.TRADES_SCHEMA)
        conn.commit()
        cur.execute("DELETE FROM trades")
        conn.commit()
    yield


def _insert_trade(order_id, ticker="SPY", direction="BULL", pnl=100.0, outcome="WIN",
                   status="closed", exit_filled_at=None):
    with psycopg2.connect(db.DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO trades (alpaca_order_id, ticker, direction, qty, "
            "entry_fill_price, intended_stop, exit_fill_price, pnl_usd, outcome, "
            "status, exit_filled_at) VALUES (%s, %s, %s, 10, 100.0, 99.0, 101.0, "
            "%s, %s, %s, %s)",
            (order_id, ticker, direction, pnl, outcome, status, exit_filled_at),
        )
        conn.commit()


def test_query_trades_filters_by_ticker():
    _insert_trade("o1", ticker="SPY", exit_filled_at=datetime(2026, 6, 15, tzinfo=timezone.utc))
    _insert_trade("o2", ticker="QQQ", exit_filled_at=datetime(2026, 6, 15, tzinfo=timezone.utc))

    trades = db.query_trades(ticker="SPY")

    assert len(trades) == 1
    assert trades[0]["ticker"] == "SPY"


def test_query_trades_filters_by_direction():
    _insert_trade("o1", direction="BULL", exit_filled_at=datetime(2026, 6, 15, tzinfo=timezone.utc))
    _insert_trade("o2", direction="BEAR", exit_filled_at=datetime(2026, 6, 15, tzinfo=timezone.utc))

    trades = db.query_trades(direction="BEAR")

    assert len(trades) == 1
    assert trades[0]["direction"] == "BEAR"


def test_query_trades_filters_by_date_range():
    _insert_trade("o1", exit_filled_at=datetime(2026, 6, 1, tzinfo=timezone.utc))
    _insert_trade("o2", exit_filled_at=datetime(2026, 6, 15, tzinfo=timezone.utc))
    _insert_trade("o3", exit_filled_at=datetime(2026, 6, 30, tzinfo=timezone.utc))

    trades = db.query_trades(since="2026-06-10", until="2026-06-20")

    assert len(trades) == 1


def test_query_trades_excludes_open_trades():
    _insert_trade("o1", status="open", exit_filled_at=datetime(2026, 6, 15, tzinfo=timezone.utc))
    assert db.query_trades() == []


def test_query_trades_no_filters_returns_all_closed_trades():
    _insert_trade("o1", exit_filled_at=datetime(2026, 6, 1, tzinfo=timezone.utc))
    _insert_trade("o2", exit_filled_at=datetime(2026, 6, 2, tzinfo=timezone.utc))
    assert len(db.query_trades()) == 2


def test_query_trades_returns_native_floats_and_iso_dates():
    _insert_trade("o1", pnl=123.45, exit_filled_at=datetime(2026, 6, 15, 14, 30, tzinfo=timezone.utc))
    trade = db.query_trades()[0]

    assert isinstance(trade["pnl_usd"], float)
    assert isinstance(trade["exit_filled_at"], str)
