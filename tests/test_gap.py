"""The funding gap (v6): dollars beyond own cash, with customers' advances taken out."""
import pandas as pd
import pytest

from rot import gap, seriesio
from rot.collectors.fmp import advances


def test_words():
    assert gap.words(120, 100, 130, 100) == "paying its way"
    assert gap.words(120, 100, 110, 100) == "building faster than cash"
    assert gap.words(120, 100, 90, 100) == "building on less cash"
    assert gap.words(80, 100, 100, 100) == "slowing"
    assert gap.words(80, 100, 80, 100) == "in retreat"
    assert gap.words(103, 100, 60, 100) == "holding steady"


def test_advances_sum_every_line():
    rows = [{"date": "2026-08-31", "data": {
        "increasedecreaseindeferredrevenuesfromcustomerprepaymentswithsignificantfinancingcomponent": 11363,
        "increasedecreaseinotherdeferredrevenues": 3997, "increasedecreaseinaccountsreceivable": 5}},
        {"date": "2026-05-31", "data": {"netincomeloss": 1}}]
    df = advances(rows)
    assert df["value"].tolist() == [15360.0] and df["date"].tolist() == ["2026-08-31"]


def test_a_prepayment_does_not_move_the_gap(monkeypatch):
    real = seriesio.quarters
    base = gap.funding_gap("2026-12-28")
    def plus5(t, c, asof=None):
        s = real(t, c, asof).copy()
        if t == "CRWV" and c in ("ocf", "advances") and pd.Timestamp("2026-09-30") in s.index:
            s[pd.Timestamp("2026-09-30")] += 5e9
        return s
    monkeypatch.setattr(gap, "quarters", plus5)
    assert gap.funding_gap("2026-12-28")["gap_usd"] == pytest.approx(base["gap_usd"])


def test_no_netting_and_all_firms_present():
    g = gap.funding_gap("2026-12-28")
    assert len(g["firms"]) == 9
    assert g["gap_usd"] == pytest.approx(sum(f["gap_usd"] for f in g["firms"]))
    assert g["gap_usd"] > g["gap_before_advances_usd"]
    assert sum(g["covered"].values()) == pytest.approx(1)


def test_known_oracle_and_nebius_advances():
    f = {x["ticker"]: x for x in gap.funding_gap("2026-12-28")["firms"]}
    assert f["ORCL"]["advances_usd"] == pytest.approx(-217e6 + 4592e6 + 15360e6 - 2591e6)
    assert f["NBIS"]["advances_usd"] == pytest.approx(1556e6 + 3200.6e6 + 1197.1e6 + 3434e6)


def test_every_quarter_has_an_advances_reading():
    assert gap.missing_advances("2026-12-28") == []
