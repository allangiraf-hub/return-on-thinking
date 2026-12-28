"""What AI suppliers put behind their own customers: equity paid, money promised, debts guaranteed.

Read from the suppliers' filings, one row per disclosed total, in data/curated/supplier_support.csv.
The three kinds are never added together: cash paid is gone, a promise may never be drawn, and a
guarantee is a cap that costs nothing unless the customer defaults.
"""
from __future__ import annotations

import pandas as pd

from .config import CURATED

KINDS = ("equity_paid", "equity_promised", "loan_promised", "guarantee")
LABS = ("OpenAI", "Anthropic", "Anthropic lease vehicle")
STALE_DAYS = 160   # a quarter plus the slowest filer


def load_support() -> pd.DataFrame:
    df = pd.read_csv(CURATED / "supplier_support.csv", parse_dates=["as_of"])
    bad = set(df["kind"]) - set(KINDS)
    if bad:
        raise ValueError(f"supplier_support.csv: unknown kind {bad}")
    if df[["supplier", "beneficiary", "amount_usd", "as_of", "source_url"]].isna().any().any():
        raise ValueError("supplier_support.csv: supplier, beneficiary, amount, date and source are required")
    return df


def support() -> dict:
    df = load_support()
    g = df["kind"] == "guarantee"
    df["group"] = df["kind"].map({"equity_paid": "paid", "equity_promised": "promised", "loan_promised": "promised", "guarantee": "guaranteed"})
    t = df.pivot_table(index="supplier", columns="group", values="amount_usd", aggfunc="sum").fillna(0.0)
    tot = {k: float(t[k].sum()) for k in ("paid", "promised", "guaranteed")}
    labs = df[df["beneficiary"].isin(LABS)].groupby("group")["amount_usd"].sum()
    return {"total": tot, "to_two_labs": {k: float(labs.get(k, 0.0)) for k in tot},
            "guaranteed_in_force_usd": float(df.loc[g, "in_force_usd"].sum()),
            "suppliers": [{"supplier": s, **{k: float(r[k]) for k in tot}} for s, r in t.iterrows()],
            "rows": [{**r, "as_of": r["as_of"].date().isoformat(), "in_force_usd": None if pd.isna(r["in_force_usd"]) else r["in_force_usd"]}
                     for r in df.drop(columns="group").to_dict("records")]}


def stale(today=None) -> list[str]:
    """Suppliers whose newest row is older than a filing cycle: read their latest report by hand."""
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.today().normalize()
    df = load_support()
    df = df[df["supplier"].isin(["Nvidia", "Amazon", "Alphabet", "Broadcom", "AMD", "Microsoft"])]
    last = df.groupby("supplier")["as_of"].max()
    return [f"{s} {d.date()}" for s, d in last.items() if (today - d).days > STALE_DAYS]
