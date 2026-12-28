"""FMP (Ultimate plan): earnings-call transcripts and statements for filers
EDGAR cannot cover (foreign private issuers, e.g. Nebius).

Secret: FMP_API_KEY (env). Full transcripts are licensed content and are
NEVER committed - they are fetched, scanned for revenue statements, and only
short verbatim hit sentences (fair-use quotes with provenance) are stored in
data/raw/transcript_hits.csv for human review into curated/ai_revenue.csv.
"""
from __future__ import annotations

import os
import re

import pandas as pd
import requests

from ..config import RAW
from ..seriesio import write_series
from ..universe import load_universe

BASE = "https://financialmodelingprep.com/stable"
HITS_FILE = RAW / "transcript_hits.csv"
BACKFILL_FROM = 2023

# Sentences worth a human look: money amounts near AI/run-rate language.
PATTERN = re.compile(
    r"(annualized|run[- ]?rate|ARR\b|AI revenue|artificial intelligence revenue|"
    r"AI business|backlog|remaining performance obligation|RPO\b|Azure AI|AI cloud)",
    re.I,
)
MONEY = re.compile(r"\$\s?\d[\d,.]*\s*(billion|million|bn|mn|m\b|b\b)", re.I)

FOREIGN_FILERS = {"NBIS"}  # no us-gaap XBRL; statements come via FMP
STARTS = {"NBIS": "2024-07-01"}  # before this the ticker is Yandex N.V., a search company, not a neocloud
GAP_FILL = {"APLD", "CRWV", "IREN"}  # young filers: EDGAR lacks some quarters; see seriesio.trailing_year


def _key() -> str:
    k = os.environ.get("FMP_API_KEY")
    if not k:
        raise RuntimeError("FMP_API_KEY not set")
    return k


def _get(path: str, **params) -> list | dict:
    params["apikey"] = _key()
    r = requests.get(f"{BASE}/{path}", params=params, timeout=120)
    r.raise_for_status()
    return r.json()


def scan_transcript(ticker: str, year: int, quarter: int) -> list[dict]:
    data = _get("earning-call-transcript", symbol=ticker, year=year, quarter=quarter)
    if not data:
        return []
    content = data[0].get("content", "")
    date = data[0].get("date", f"{year}-Q{quarter}")
    hits = []
    for sent in re.split(r"(?<=[.!?])\s+", content):
        if PATTERN.search(sent) and MONEY.search(sent) and len(sent) < 600:
            hits.append(
                {
                    "ticker": ticker, "year": year, "quarter": quarter,
                    "call_date": str(date)[:10], "sentence": sent.strip(),
                    "status": "candidate",
                }
            )
    return hits


def transcript_dates(ticker: str) -> list[tuple[int, int]]:
    data = _get("earning-call-transcript-dates", symbol=ticker)
    return [(d["fiscalYear"], d["quarter"]) for d in data if int(d["fiscalYear"]) >= BACKFILL_FROM]


def append_hits(rows: list[dict]) -> int:
    if not rows:
        return 0
    new = pd.DataFrame(rows)
    HITS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if HITS_FILE.exists():
        hist = pd.read_csv(HITS_FILE)
        new = pd.concat([hist, new], ignore_index=True)
        new = new.drop_duplicates(["ticker", "year", "quarter", "sentence"])
    new.to_csv(HITS_FILE, index=False)
    return len(new)


def _signed(concept: str, v) -> float:
    """Capex arrives negative and is stored positive; cash flow keeps its sign (abs() used to turn
    Nebius's cash burn into cash earned); net repayment of debt is not an issue of debt."""
    v = float(v or 0)
    return abs(v) if concept == "capex" else v if concept == "ocf" else max(0.0, v)


ADVANCE_LINE = re.compile(r"increasedecreasein.*(deferredrevenue|contractwithcustomerliability)")


def advances(rows: list[dict]) -> pd.DataFrame:
    """Rise in customers' advance payments, by quarter, from as-reported cash flow statements.

    Sums every deferred-revenue and contract-liability line, because Oracle files large
    prepayments on a line of its own. A statement with no such line gives no row."""
    out = []
    for r in rows or []:
        hit = [float(v or 0) for k, v in (r.get("data") or {}).items() if ADVANCE_LINE.match(k)]
        if hit:
            out.append({"date": r["date"], "value": sum(hit)})
    return pd.DataFrame(out, columns=["date", "value"])


def _store(sid: str, df: pd.DataFrame, path: str, ticker: str) -> list[str]:
    if df.empty:
        return []
    df = df.drop_duplicates("date").assign(unit="USD", source_url=f"{BASE}/{path}?symbol={ticker}", tier="T2")
    write_series(sid, df)
    return [sid]


def run_funding() -> list[str]:
    """Advance payments, cash held, debt, operating profit and interest for every builder."""
    uni, written = load_universe(), []
    for t in uni[uni.bucket.isin(["hyperscaler", "neocloud"])].ticker:
        path = "cash-flow-statement-as-reported"
        try:
            adv = advances(_get(path, symbol=t, period="quarter", limit=20))
        except requests.HTTPError:
            adv = pd.DataFrame()   # foreign filers have no as-reported statement; see cash_flow_fill.csv
        written += _store(f"fmp_{t.lower()}_advances_q", adv, path, t)
        path = "balance-sheet-statement"
        rows = [r for r in _get(path, symbol=t, period="quarter", limit=20) if r["date"] >= STARTS.get(t, "")]
        for name, field in (("cash", "cashAndShortTermInvestments"), ("debt", "totalDebt")):
            df = pd.DataFrame([{"date": r["date"], "value": float(r.get(field) or 0)} for r in rows])
            written += _store(f"fmp_{t.lower()}_{name}_q", df, path, t)
        path = "income-statement"
        rows = [r for r in _get(path, symbol=t, period="quarter", limit=20) if r["date"] >= STARTS.get(t, "")]
        for name, field in (("opinc", "operatingIncome"), ("interest", "interestExpense")):
            df = pd.DataFrame([{"date": r["date"], "value": float(r.get(field) or 0)} for r in rows])
            written += _store(f"fmp_{t.lower()}_{name}_q", df, path, t)
    return written


def run() -> list[str]:
    """Weekly mode: scan only the latest transcript per ticker; pull NBIS statements."""
    written = []
    for _, firm in load_universe().iterrows():
        try:
            dates = transcript_dates(firm.ticker)
        except requests.HTTPError:
            continue
        if dates:
            y, q = sorted(dates)[-1]
            append_hits(scan_transcript(firm.ticker, y, q))
    for ticker in sorted(FOREIGN_FILERS | GAP_FILL):
        try:
            rows = _get("cash-flow-statement", symbol=ticker, period="quarter", limit=40)
        except requests.HTTPError:
            # some symbols only resolve on the v3 path
            r = requests.get(
                f"https://financialmodelingprep.com/api/v3/cash-flow-statement/{ticker}",
                params={"period": "quarter", "limit": 40, "apikey": _key()}, timeout=120)
            r.raise_for_status()
            rows = r.json()
        for concept, field in [("capex", "capitalExpenditure"), ("ocf", "operatingCashFlow"),
                               ("debt_issued", "netDebtIssuance")]:
            if ticker not in FOREIGN_FILERS and concept == "debt_issued":
                continue
            df = pd.DataFrame(
                {
                    "date": [r["date"] for r in rows],
                    "value": [_signed(concept, r.get(field)) for r in rows],
                    "unit": "USD",
                    "source_url": f"{BASE}/cash-flow-statement?symbol={ticker}",
                    "tier": "T2",
                }
            )
            # an operating cash flow of exactly zero is the vendor's blank for an unfiled quarter
            df = df[df["value"] != 0] if concept == "ocf" else df[df["value"] > 0]
            df = df[df["date"] >= STARTS.get(ticker, "")]
            if not df.empty:
                sid = f"fmp_{ticker.lower()}_{concept}_q"
                write_series(sid, df)
                written.append(sid)
    return written
