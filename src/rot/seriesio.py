"""The collector contract: every series row carries its evidence.

Columns: series_id, date, value, unit, source_url, retrieved_at, tier.
tier: T1 = filed/official, T2 = company-stated, T3 = press-reported.
Collectors raise on schema drift rather than silently adapting.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from .config import CURATED, SERIES

REQUIRED = ["series_id", "date", "value", "unit", "source_url", "retrieved_at", "tier"]
TIERS = {"T1", "T2", "T3"}


def validate(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"series frame missing columns: {missing}")
    if df["value"].isna().any():
        raise ValueError("series frame contains NaN values")
    bad = set(df["tier"].unique()) - TIERS
    if bad:
        raise ValueError(f"unknown tiers: {bad}")
    return df


def write_series(series_id: str, df: pd.DataFrame) -> pd.DataFrame:
    """Validate and write one series to data/series/<series_id>.csv (full replace)."""
    df = df.copy()
    df["series_id"] = series_id
    df["retrieved_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    df = validate(df[REQUIRED + [c for c in df.columns if c not in REQUIRED]])
    df = df.sort_values("date")
    SERIES.mkdir(parents=True, exist_ok=True)
    df.to_csv(SERIES / f"{series_id}.csv", index=False)
    return df


def append_snapshot(series_id: str, df: pd.DataFrame) -> pd.DataFrame:
    """Append-only writer for irreplaceable snapshot series (GPU prices).
    Idempotent within a day; never deletes history."""
    df = df.copy()
    df["series_id"] = series_id
    df["retrieved_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    df = validate(df[REQUIRED + [c for c in df.columns if c not in REQUIRED]])
    path = SERIES / f"{series_id}.csv"
    SERIES.mkdir(parents=True, exist_ok=True)
    if path.exists():
        hist = pd.read_csv(path)
        today_dates = set(df["date"].astype(str))
        hist = hist[~hist["date"].astype(str).isin(today_dates)]
        df = pd.concat([hist, df], ignore_index=True)
    df = df.sort_values("date")
    df.to_csv(path, index=False)
    return df


def read_series(series_id: str) -> pd.DataFrame:
    path = SERIES / f"{series_id}.csv"
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    return df


# Firms whose filed XBRL capex tag misses part of the build: IREN reports GPUs on their own line
# ("payments for computer hardware"), so its PP&E tag alone understates capex (v5.3).
VENDOR_FIRST = {("IREN", "capex")}


def _fill(df: pd.DataFrame, ticker: str, concept: str) -> pd.DataFrame:
    """Add the hand-read quarters no feed supplies (data/curated/cash_flow_fill.csv). They win over
    the feed for the same date: each row is there because the feed is empty or wrong."""
    p = CURATED / "cash_flow_fill.csv"
    if not p.exists():
        return df
    c = pd.read_csv(p, parse_dates=["date"])
    c = c[(c["ticker"] == ticker.upper()) & (c["concept"] == concept)]
    if c.empty:
        return df
    return pd.concat([df[~df["date"].isin(c["date"])], c[["date", "value"]]], ignore_index=True).sort_values("date")


def quarters(ticker: str, concept: str, asof=None) -> pd.Series:
    """Every quarter known from any source, by quarter-end: curated, then the first source in order."""
    order = ("fmp", "edgar") if (ticker.upper(), concept) in VENDOR_FIRST or concept == "advances" else ("edgar", "fmp")
    s = pd.Series(dtype=float)
    for src in order:
        try:
            d = read_series(f"{src}_{ticker.lower()}_{concept}_q")
        except FileNotFoundError:
            continue
        s = s.combine_first(pd.Series(d["value"].values, index=d["date"] + pd.offsets.MonthEnd(0)).groupby(level=0).last())
    c = _fill(pd.DataFrame({"date": pd.to_datetime([]), "value": []}), ticker, concept)
    if len(c):
        c = pd.Series(c["value"].values.astype(float), index=pd.DatetimeIndex(c["date"]) + pd.offsets.MonthEnd(0))
        s = c.combine_first(s) if len(s) else c
    s = s.sort_index()
    return s if asof is None or s.empty else s[s.index <= pd.Timestamp(asof)]


def flow_series(ticker: str, concept: str, asof=None) -> pd.DataFrame | None:
    """One firm's quarterly cash-flow line, oldest first, truncated at asof."""
    order = ("fmp", "edgar") if (ticker.upper(), concept) in VENDOR_FIRST else ("edgar", "fmp")
    for src in order:
        try:
            df = _fill(read_series(f"{src}_{ticker.lower()}_{concept}_q"), ticker, concept).sort_values("date")
        except FileNotFoundError:
            continue
        return df if asof is None else df[df["date"] <= pd.Timestamp(asof)]
    return None


def trailing_year(ticker: str, concept: str, asof=None) -> float | None:
    """Sum of the last four CONSECUTIVE quarters, from the first source that has them. Returns
    None when none does: summing the last four rows whatever their dates is what hid cash-burn
    quarters until v5.3."""
    order = ("fmp", "edgar") if (ticker.upper(), concept) in VENDOR_FIRST else ("edgar", "fmp")
    for src in order:
        try:
            df = _fill(read_series(f"{src}_{ticker.lower()}_{concept}_q"), ticker, concept).sort_values("date")
        except FileNotFoundError:
            continue
        d = (df if asof is None else df[df["date"] <= pd.Timestamp(asof)]).tail(4)
        if len(d) == 4 and (d["date"].iloc[-1] - d["date"].iloc[0]).days <= 290:
            return float(d["value"].sum())
    return None
