"""What new loans cost: fixed-rate secured bonds, due in about five years, sold to build data centres.

One kind of loan, so that prices can be compared. Terms come from the borrowers' own releases and filings,
kept in data/curated/building_bonds.csv. The yield assumes the bond is held for five years and repaid in one
sum at the end; most repay a little on the way, which would raise the yield slightly where the bond was sold
below face value. The premium is the yield less that of five-year US government bonds on the day of pricing.
"""
from __future__ import annotations

import re

import pandas as pd

from .config import CURATED

FILE = CURATED / "building_bonds.csv"
HALF_YEARS = 10


def yield_at_issue(coupon: float, price: float, n: int = HALF_YEARS) -> float:
    """Yearly yield, per cent, with half-yearly interest: the rate at which payments are worth the price."""
    lo, hi = 0.0, 0.5
    for _ in range(60):
        mid = (lo + hi) / 2
        worth = sum(coupon / 2 / (1 + mid / 2) ** k for k in range(1, n + 1)) + 100 / (1 + mid / 2) ** n
        lo, hi = (mid, hi) if worth > price else (lo, mid)
    return 100 * (lo + hi) / 2


def load() -> pd.DataFrame:
    df = pd.read_csv(FILE).sort_values("priced")
    df["yield_pct"] = [round(yield_at_issue(c, p), 3) for c, p in zip(df["coupon_pct"], df["price"])]
    df["premium_pct"] = (df["yield_pct"] - df["treasury_5y_pct"]).round(2)
    return df


KIND = re.compile(r"\bsecured\b.{0,30}\bnotes\b.{0,40}?\b(?:due|maturing)\b.{0,20}?\b203[0-3]\b", re.I | re.S)
NOT_THESE: set[str] = set()   # ledger ids whose notes only mention such a bond


def missing() -> list[str]:
    """Ledger rows that read like one of these bonds but are not in the table."""
    led = pd.read_csv(CURATED / "ledger.csv")
    led = led[led["instrument"].isin(["abs", "spv", "private_credit"]) & (led["announced_date"] >= "2026")]
    have = set(pd.read_csv(FILE)["id"]) | NOT_THESE
    return [r.id for r in led.itertuples() if KIND.search(str(r.notes)) and r.id not in have]
