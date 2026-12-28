"""FMP revenue collector (v5) - self-refresh the Cp numerator.

Replaces hand-pinned ai_revenue.csv rows for the two mechanical revenue inputs:
  * neocloud total revenue  -> quarterly income-statement revenue per pure-play
    (CRWV, IREN, APLD), written as fmp_<t>_revenue_q; dials takes the trailing 4q.
  * cloud-segment revenue    -> annual revenue-product-segmentation, the cloud line
    per hyperscaler (GOOGL "Google Cloud", ORCL "Cloud And License Business" = "Cloud" + "Software"),
    written as fmp_<t>_cloud_segment_rev_a; dials applies the AI-share band.

Stated AI ARR (Microsoft/Amazon/Nebius) stays in the curated CSV - those are
verbatim earnings-call quotes that need human review, not a mechanical series.

Secret: FMP_API_KEY (env). Validated 2026-06-13: the trailing-4q sums reproduce
the pinned figures exactly (CRWV $6.23bn, IREN $0.76bn, APLD $0.36bn) and the
segment lines match the 10-Ks (Google Cloud $58.7bn, Oracle $49.2bn).
"""
from __future__ import annotations

import os

import pandas as pd
import requests

from ..seriesio import write_series

BASE = "https://financialmodelingprep.com/stable"
NEOCLOUDS = ["CRWV", "IREN", "APLD"]
# ticker -> alternative label sets for the cloud line, newest scheme first. The segment value is
# the SUM of the first set that is fully present in a row. v5.2.1 (2026-12-28): in October 2026
# FMP relabelled Oracle FY2022-FY2027Q1 from "Cloud And License Business" to "Cloud" + "Software"
# (same perimeter: FY2025 24.507 + 24.724 = 49.231 vs 49.230 filed). Matching one label only made
# the feed fall back silently to FY2021 ($34.1bn) for ten weekly refreshes.
CLOUD_SEGMENT = {"GOOGL": [("Google Cloud",)],
                 "ORCL": [("Cloud And License Business",), ("Cloud", "Software")]}
# v5.2 (2026-08-11): quarterly segment series for a trailing-4q revenue base - the annual
# series lags the 10-K by up to a year (review 2026-08-11: FY2025 $58.7bn vs TTM $77.6bn).
# v5.2.1: ORCL joins - the FY2026 re-cut was reviewed and is a relabelling, not a new perimeter.
CLOUD_SEGMENT_Q = CLOUD_SEGMENT
# A cloud segment whose newest quarter is older than this is a dead feed, not a slow filer.
MAX_SEGMENT_AGE_DAYS = 200


def _segment_value(data: dict, label_sets: list[tuple[str, ...]]) -> float | None:
    for labels in label_sets:
        if all(data.get(lab) for lab in labels):
            return float(sum(abs(data[lab]) for lab in labels))
    return None


def _assert_fresh(sid: str, newest, today=None) -> None:
    """Raise when a segment series has stopped advancing, so the CI canary files an issue."""
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.today()
    age = (today - pd.Timestamp(newest)).days
    if age > MAX_SEGMENT_AGE_DAYS:
        raise RuntimeError(f"{sid}: newest quarter {newest} is {age} days old - label change or dead feed")


def _key() -> str:
    k = os.environ.get("FMP_API_KEY")
    if not k:
        raise RuntimeError("FMP_API_KEY not set")
    return k


def _get(path: str, **params) -> list:
    params["apikey"] = _key()
    r = requests.get(f"{BASE}/{path}", params=params, timeout=120)
    r.raise_for_status()
    return r.json()


def _neocloud_revenue(ticker: str) -> str | None:
    rows = _get("income-statement", symbol=ticker, period="quarter", limit=8)
    recs = [{"date": r["date"], "value": abs(r.get("revenue") or 0)} for r in rows if r.get("revenue")]
    if not recs:
        return None
    df = pd.DataFrame(recs)
    df["unit"] = "USD"
    df["source_url"] = f"{BASE}/income-statement?symbol={ticker}&period=quarter"
    df["tier"] = "T1"
    sid = f"fmp_{ticker.lower()}_revenue_q"
    write_series(sid, df[df["value"] > 0])
    return sid


def _cloud_segment(ticker: str, label_sets: list) -> str | None:
    rows = _get("revenue-product-segmentation", symbol=ticker, period="annual", limit=6)
    recs = []
    for r in rows:
        data = r.get("data") or {}
        v = _segment_value(data, label_sets)
        if v:
            recs.append({"date": r["date"], "value": v})
    if not recs:
        return None
    df = pd.DataFrame(recs)
    df["unit"] = "USD"
    df["source_url"] = f"{BASE}/revenue-product-segmentation?symbol={ticker}"
    df["tier"] = "T1"
    sid = f"fmp_{ticker.lower()}_cloud_segment_rev_a"
    write_series(sid, df[df["value"] > 0])
    return sid


def _cloud_segment_q(ticker: str, label_sets: list) -> str | None:
    rows = _get("revenue-product-segmentation", symbol=ticker, period="quarter", limit=24)
    recs = []
    for r in rows:
        data = r.get("data") or {}
        v = _segment_value(data, label_sets)
        if v:
            recs.append({"date": r["date"], "value": v})
    if not recs:
        return None
    df = pd.DataFrame(recs)
    df["unit"] = "USD"
    df["source_url"] = f"{BASE}/revenue-product-segmentation?symbol={ticker}&period=quarter"
    df["tier"] = "T1"
    sid = f"fmp_{ticker.lower()}_cloud_segment_rev_q"
    write_series(sid, df[df["value"] > 0])
    _assert_fresh(sid, df["date"].max())
    return sid


def run() -> list[str]:
    written = []
    for tk in NEOCLOUDS:
        try:
            sid = _neocloud_revenue(tk)
            if sid:
                written.append(sid)
        except requests.HTTPError:
            continue
    for tk, label in CLOUD_SEGMENT.items():
        try:
            sid = _cloud_segment(tk, label)
            if sid:
                written.append(sid)
        except requests.HTTPError:
            continue
    for tk, label in CLOUD_SEGMENT_Q.items():
        try:
            sid = _cloud_segment_q(tk, label)
            if sid:
                written.append(sid)
        except requests.HTTPError:
            continue
    return written
