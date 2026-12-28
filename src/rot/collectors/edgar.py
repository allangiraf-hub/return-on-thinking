"""Capex, operating cash flow and debt issuance for the K-holder universe.

Reuses potindicators' EDGAR functions (tag fallback, YTD differencing).
Writes per-firm quarterly series with the filing as evidence.
"""
from __future__ import annotations

import pandas as pd
from potindicators import edgar as pe


def signed_quarters(raw: pd.DataFrame) -> pd.DataFrame:
    """Quarterly values from year-to-date filings, KEEPING negative quarters.

    potindicators.quarterly_values drops usd <= 0, which is right for capex and silently deletes
    every quarter of cash burn from operating cash flow. A difference that spans more than one
    quarter (an annual figure with no quarterly filings behind it) is not a quarter and is left out.
    """
    if raw.empty:
        return raw
    d = raw[raw["form"].isin(["10-K", "10-Q"])].copy()
    d = d[(d["end"] - d["start"]).dt.days < 400]
    d = d.sort_values("filed").drop_duplicates(["start", "end"], keep="last")
    rows = []
    for start, grp in d.groupby("start"):
        prev, prev_end = 0.0, start
        for _, r in grp.sort_values("end").iterrows():
            if (r["end"] - prev_end).days <= 100:
                rows.append({"period_end": r["end"], "usd": r["val"] - prev, "filed": r["filed"]})
            prev, prev_end = r["val"], r["end"]
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("filed").drop_duplicates("period_end", keep="last").sort_values("period_end")


def _quarters(raw: pd.DataFrame) -> pd.DataFrame:
    """Defensive wrapper: quarterly_values raises on frames that yield no
    quarters (young filers, sparse tags); treat that as 'no data'."""
    try:
        q = pe.quarterly_values(raw)
    except KeyError:
        return pd.DataFrame()
    return q if not q.empty else pd.DataFrame()

from ..config import TAG_CAPEX, TAG_DEBT_ISSUED, TAG_OCF
from ..seriesio import write_series
from ..universe import load_universe

TAG_ADVANCES = ["IncreaseDecreaseInContractWithCustomerLiability", "IncreaseDecreaseInDeferredRevenue"]
CONCEPTS = {"capex": TAG_CAPEX, "ocf": TAG_OCF, "debt_issued": TAG_DEBT_ISSUED, "advances": TAG_ADVANCES}
SIGNED = {"ocf", "advances"}


def run() -> list[str]:
    written = []
    for _, firm in load_universe().iterrows():
        for concept, tags in CONCEPTS.items():
            raw = pe.concept_with_fallback(int(firm.cik), tags)
            if raw.empty:
                continue
            q = signed_quarters(raw) if concept in SIGNED else _quarters(raw)
            if q.empty:
                continue
            df = pd.DataFrame(
                {
                    "date": q["period_end"].dt.date.astype(str),
                    "value": q["usd"],
                    "unit": "USD",
                    "source_url": f"https://data.sec.gov/api/xbrl/companyconcept/CIK{int(firm.cik):010d}/us-gaap/{tags[0]}.json",
                    "tier": "T1",
                }
            )
            sid = f"edgar_{firm.ticker.lower()}_{concept}_q"
            write_series(sid, df)
            written.append(sid)
    return written
