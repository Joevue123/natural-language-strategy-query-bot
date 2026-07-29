"""Read-only against the `trades` table owned by Project #31 (Trade Journal
Database) -- this project never writes to it. `query_trades` is the one
flexible, parameterized read Claude is allowed to call as a tool (see
`answer_question.py`) -- Claude never gets a raw SQL connection or gets to
compose its own WHERE clause. The CREATE TABLE below exists only so this
repo is runnable/testable standalone against a disposable Postgres.
"""
from __future__ import annotations

import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras

DATABASE_URL = os.getenv("DATABASE_URL")

TRADES_SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
    id               BIGSERIAL PRIMARY KEY,
    alpaca_order_id  TEXT UNIQUE NOT NULL,
    ticker           TEXT NOT NULL,
    direction        TEXT NOT NULL,
    score            INT,
    cq               TEXT,
    qty              NUMERIC,
    entry_fill_price NUMERIC,
    intended_stop    NUMERIC,
    exit_fill_price  NUMERIC,
    exit_filled_at   TIMESTAMPTZ,
    outcome          TEXT,
    pnl_usd          NUMERIC,
    status           TEXT NOT NULL DEFAULT 'open'
);
"""


@contextmanager
def _conn():
    conn = psycopg2.connect(DATABASE_URL)
    try:
        yield conn
    finally:
        conn.close()


def init_schema() -> None:
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(TRADES_SCHEMA)
        conn.commit()


def query_trades(
    ticker: str | None = None,
    direction: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> list[dict]:
    """Closed trades matching the optional filters, most recent first.
    since/until: YYYY-MM-DD (ET calendar date the trade's exit filled on),
    inclusive on both ends -- same date-boundary convention as Project
    #29's, #35's, and #41's db.py.
    """
    clauses = ["status = 'closed'"]
    params: list[str] = []
    if ticker is not None:
        clauses.append("ticker = %s")
        params.append(ticker.upper())
    if direction is not None:
        clauses.append("direction = %s")
        params.append(direction.upper())
    if since is not None:
        clauses.append("(exit_filled_at AT TIME ZONE 'America/New_York')::date >= %s")
        params.append(since)
    if until is not None:
        clauses.append("(exit_filled_at AT TIME ZONE 'America/New_York')::date <= %s")
        params.append(until)

    query = (
        "SELECT ticker, direction, cq, qty, entry_fill_price, intended_stop, "
        "exit_fill_price, pnl_usd, outcome, exit_filled_at FROM trades WHERE "
        + " AND ".join(clauses) + " ORDER BY exit_filled_at DESC"
    )

    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(query, params)
        return [
            {**row,
             "qty": float(row["qty"]) if row["qty"] is not None else None,
             "entry_fill_price": float(row["entry_fill_price"]) if row["entry_fill_price"] is not None else None,
             "intended_stop": float(row["intended_stop"]) if row["intended_stop"] is not None else None,
             "exit_fill_price": float(row["exit_fill_price"]) if row["exit_fill_price"] is not None else None,
             "pnl_usd": float(row["pnl_usd"]) if row["pnl_usd"] is not None else None,
             "exit_filled_at": row["exit_filled_at"].isoformat() if row["exit_filled_at"] else None}
            for row in cur.fetchall()
        ]
