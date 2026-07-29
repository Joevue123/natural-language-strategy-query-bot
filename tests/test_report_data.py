import pytest

import report_data as rd


def _trade(entry=100.0, stop=99.0, qty=10.0, pnl=50.0, outcome="WIN"):
    return {"entry_fill_price": entry, "intended_stop": stop, "qty": qty, "pnl_usd": pnl, "outcome": outcome}


def test_compute_r_multiple_basic():
    trade = _trade(entry=100.0, stop=99.0, qty=10.0, pnl=100.0)
    assert rd.compute_r_multiple(trade) == pytest.approx(10.0)


def test_compute_r_multiple_none_when_zero_risk():
    assert rd.compute_r_multiple(_trade(entry=100.0, stop=100.0)) is None


def test_build_report_empty():
    report = rd.build_report([])
    assert report["trade_count"] == 0
    assert report["win_rate"] is None


def test_build_report_basic_stats():
    trades = [_trade(pnl=100.0, outcome="WIN"), _trade(pnl=-50.0, outcome="LOSS")]
    report = rd.build_report(trades)

    assert report["trade_count"] == 2
    assert report["total_pnl"] == pytest.approx(50.0)
    assert report["win_rate"] == pytest.approx(50.0)
    assert report["wins"] == 1
    assert report["losses"] == 1
