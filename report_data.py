"""Computes P&L, win rate, and R-multiple stats from a set of closed
trades -- pure logic, no network/DB. Identical formula to Project #35's,
#19's, and #41's `report_data.py`: pnl_usd as a multiple of the dollar
risk the trade was entered with (entry vs. intended stop, times size).
"""
from __future__ import annotations

import statistics


def compute_r_multiple(trade: dict) -> float | None:
    """None if the risk can't be determined (missing stop/entry, or zero risk)."""
    entry = trade.get("entry_fill_price")
    stop = trade.get("intended_stop")
    qty = trade.get("qty")
    pnl = trade.get("pnl_usd")

    if entry is None or stop is None or qty is None or pnl is None:
        return None

    risk_per_share = abs(entry - stop)
    if risk_per_share <= 0:
        return None

    total_risk = risk_per_share * qty
    if total_risk <= 0:
        return None

    return pnl / total_risk


def build_report(trades: list[dict]) -> dict:
    """Trades with an unknown outcome value are counted toward
    trade_count/P&L but not toward win rate's win/loss buckets.
    """
    if not trades:
        return {
            "trade_count": 0, "total_pnl": 0.0, "win_rate": None,
            "wins": 0, "losses": 0, "other": 0, "avg_r": None,
        }

    total_pnl = sum(t["pnl_usd"] for t in trades)
    wins = sum(1 for t in trades if t.get("outcome") == "WIN")
    losses = sum(1 for t in trades if t.get("outcome") == "LOSS")
    other = len(trades) - wins - losses
    win_rate = wins / len(trades) * 100

    r_multiples = [compute_r_multiple(t) for t in trades]
    valid_rs = [r for r in r_multiples if r is not None]
    avg_r = statistics.mean(valid_rs) if valid_rs else None

    return {
        "trade_count": len(trades),
        "total_pnl": total_pnl,
        "win_rate": win_rate,
        "wins": wins,
        "losses": losses,
        "other": other,
        "avg_r": avg_r,
    }
