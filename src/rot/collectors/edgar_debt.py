"""Debt from the balance sheet, for firms where the vendor's total leaves lines out.

The vendor's debt lacks Amazon's current instalments and short leases, Alphabet's finance and short
leases, and Meta's current instalments (found 28 December 2026, $33bn together). Sums the filed lines at
each quarter-end; a quarter whose long-term debt is not tagged gives no row, and gap.py keeps the vendor's.
"""
from __future__ import annotations

import pandas as pd
import requests

from ..config import EDGAR_USER_AGENT
from ..seriesio import write_series
from ..universe import load_universe

URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
FIRMS = ("AMZN", "GOOGL", "META")
LONG = "LongTermDebtNoncurrent"
REST = (("DebtCurrent", "LongTermDebtCurrent"), ("ShortTermBorrowings", "CommercialPaper"),
        ("OperatingLeaseLiabilityCurrent",), ("OperatingLeaseLiabilityNoncurrent",), ("FinanceLeaseLiability",))


def debt(facts: dict) -> pd.DataFrame:
    """Sum of the filed debt and lease lines, by balance-sheet date, from SEC company facts."""
    gaap = facts["facts"]["us-gaap"]
    def at(tag):
        return {x["end"]: x["val"] for x in gaap.get(tag, {}).get("units", {}).get("USD", []) if "start" not in x}
    rest = [[at(t) for t in tags] for tags in REST]
    rows = []
    for end, v in sorted(at(LONG).items()):
        rows.append({"date": end, "value": float(v + sum(next((s[end] for s in line if end in s), 0) for line in rest))})
    return pd.DataFrame(rows, columns=["date", "value"])


def run() -> list[str]:
    uni, written = load_universe(), []
    for t in FIRMS:
        url = URL.format(cik=int(uni[uni.ticker == t].cik.iloc[0]))
        r = requests.get(url, headers={"User-Agent": EDGAR_USER_AGENT}, timeout=120)
        r.raise_for_status()
        df = debt(r.json())
        df = df[df["date"] >= "2021-12-31"]
        if len(df):
            sid = f"edgar_{t.lower()}_debt_q"
            write_series(sid, df.assign(unit="USD", source_url=url, tier="T1"))
            written.append(sid)
    return written
