"""The funding gap (v6): what the AI builders spend beyond the cash they earn.

Replaces the 0-to-1 fragility index on the site. That index divided the shortfall by spending at
the weakest location; the young cloud companies have always funded almost nothing themselves, so
it sat near its limit, and it FELL when lenders withdrew or customers paid in advance.

own cash = operating cash flow - rise in customers' advance payments
gap      = sum over firms of max(0, capital spending - own cash), trailing four quarters

It measures the need for outside money. It is not a probability of a crash. All capital spending
counts, not only AI; leases, dividends and share buybacks do not.
"""
from __future__ import annotations

import pandas as pd

from .seriesio import quarters, read_series
from .universe import load_universe

FLAT = 0.05            # a move under 5% of last year's spending is "flat"
NONE = 0.01            # own cash under 1% of spending counts as none
STALE_DAYS = 365       # a firm that stops filing keeps its last figures for a year, then leaves
NO_ADVANCES = {"META"}   # files no deferred-revenue line in its cash flow statement
GROUPS = {"large": "hyperscaler", "specialist": "neocloud"}


def _sum(ticker: str, end: pd.Timestamp, n: int) -> tuple[float, float, float] | None:
    """(spending, operating cash, advances) over the n quarters to `end`; None if one is missing."""
    idx = [end - pd.offsets.MonthEnd(3 * i) for i in range(n)]
    c, o, a = (quarters(ticker, k) for k in ("capex", "ocf", "advances"))
    if any(q not in c.index or q not in o.index for q in idx):
        return None
    return float(c[idx].sum()), float(o[idx].sum()), float(sum(a.get(q, 0.0) for q in idx))


def _latest(ticker: str, asof: pd.Timestamp) -> pd.Timestamp | None:
    c, o = quarters(ticker, "capex", asof), quarters(ticker, "ocf", asof)
    both = c.index.intersection(o.index)
    return both.max() if len(both) and (asof - both.max()).days <= STALE_DAYS else None


def _level(ticker: str, name: str, end: pd.Timestamp) -> float | None:
    """Balance-sheet figure at `end`. For debt, the filed lines win where they come to more than the
    vendor's total for the same date: the vendor leaves lines out (see collectors/edgar_debt.py)."""
    last = {}
    for src in ("fmp", "edgar"):
        try:
            s = read_series(f"{src}_{ticker.lower()}_{name}_q")
        except FileNotFoundError:
            continue
        s = s[s["date"] <= end].sort_values("date")
        if len(s):
            last[src] = (s["date"].iloc[-1], float(s["value"].iloc[-1]))
    if not last:
        return None
    newest = max(d for d, _ in last.values())
    return max(v for d, v in last.values() if d == newest)


def missing_advances(asof=None) -> list[str]:
    """Quarters in a firm's trailing year with no reading of advance payments. They count as zero, which
    understates the gap, so the weekly run fails loudly until they are read into cash_flow_fill.csv."""
    asof = pd.Timestamp(asof) if asof is not None else pd.Timestamp.today().normalize()
    uni, out = load_universe(), []
    for t in uni[uni.bucket.isin(GROUPS.values()) & ~uni.ticker.isin(NO_ADVANCES)].ticker:
        end = _latest(t, asof)
        have = quarters(t, "advances").index
        out += [f"{t} {q.date()}" for q in (end - pd.offsets.MonthEnd(3 * i) for i in range(4)) if q not in have] if end is not None else []
    return out


def _cover(ticker: str, asof: pd.Timestamp) -> dict | None:
    """Operating profit against interest charged, over the latest four quarters both are known.
    Times covered is None when operating profit is negative: there is nothing to cover interest with."""
    p, i = quarters(ticker, "opinc", asof), quarters(ticker, "interest", asof)
    both = p.index.intersection(i.index)
    if not len(both) or (asof - both.max()).days > STALE_DAYS:
        return None
    idx = [both.max() - pd.offsets.MonthEnd(3 * n) for n in range(4)]
    if any(q not in both for q in idx):
        return None
    profit, interest = float(p[idx].sum()), float(i[idx].sum())
    return {"to": both.max().date().isoformat(), "operating_profit_usd": profit, "interest_usd": interest,
            "quarter": {"operating_profit_usd": float(p[idx[0]]), "interest_usd": float(i[idx[0]])},
            "times": profit / interest if profit > 0 and interest > 0 else None}


def stale_debt(asof=None) -> list[str]:
    """Firms whose filed debt total lags the vendor's: until EDGAR catches up, the vendor's lower figure is used."""
    out = []
    for t in ("AMZN", "GOOGL", "META"):
        v, e = (read_series(f"{src}_{t.lower()}_debt_q")["date"].max() for src in ("fmp", "edgar"))
        if v > e:
            out.append(f"{t} {v.date()}")
    return out


def missing_interest(asof=None) -> list[str]:
    """Quarters in a firm's trailing year where a firm with more than $1bn of debt shows exactly zero
    interest, or where operating profit is exactly zero. The vendor does this when it cannot place the line; read it from the filing instead."""
    asof = pd.Timestamp(asof) if asof is not None else pd.Timestamp.today().normalize()
    uni, out = load_universe(), []
    for t in uni[uni.bucket.isin(GROUPS.values())].ticker:
        s = quarters(t, "interest", asof)
        out += [f"{t} {q.date()}" for q, v in s.tail(4).items() if v == 0 and (_level(t, "debt", q) or 0) > 1e9]
        out += [f"{t} {q.date()} operating profit" for q, v in quarters(t, "opinc", asof).tail(4).items() if v == 0]
    return out


def words(spend: float, spend0: float, cash: float, cash0: float) -> str:
    """How spending and own cash moved on a year earlier, in one phrase. For groups, never one firm."""
    ds, dc, flat = spend - spend0, cash - cash0, FLAT * spend0
    if ds > flat:
        return "building on less cash" if dc < -flat else "paying its way" if dc >= ds else "building faster than cash"
    if ds < -flat:
        return "in retreat" if dc < -flat else "slowing"
    return "holding steady"


def funding_gap(asof=None) -> dict:
    asof = pd.Timestamp(asof) if asof is not None else pd.Timestamp.today().normalize()
    uni = load_universe()
    firms, groups = [], {}
    for g, bucket in GROUPS.items():
        now = [0.0, 0.0]; ago = [0.0, 0.0]
        for t in uni[uni.bucket == bucket].ticker:
            end = _latest(t, asof)
            year = _sum(t, end, 4) if end is not None else None
            if year is None:
                continue
            spend, ocf, adv = year
            own = ocf - adv
            firms.append({"ticker": t, "group": g, "to": end.date().isoformat(), "spending_usd": spend,
                          "operating_cash_usd": ocf, "advances_usd": adv, "own_cash_usd": own,
                          "gap_usd": max(0.0, spend - own), "gap_before_advances_usd": max(0.0, spend - ocf),
                          "covers": "all" if own >= spend else "part" if own > NONE * spend else "none",
                          "cash_usd": _level(t, "cash", end), "debt_usd": _level(t, "debt", end),
                          "interest_cover": _cover(t, asof)})
            q1, q0 = _sum(t, end, 1), _sum(t, end - pd.offsets.MonthEnd(12), 1)
            if q1 and q0:   # same firms on both sides
                now = [now[0] + q1[0], now[1] + q1[1] - q1[2]]
                ago = [ago[0] + q0[0], ago[1] + q0[1] - q0[2]]
        mine = [f for f in firms if f["group"] == g]
        tot = lambda k: sum(f[k] or 0.0 for f in mine)
        groups[g] = {"firms": len(mine), "spending_usd": tot("spending_usd"), "own_cash_usd": tot("own_cash_usd"),
                     "gap_usd": tot("gap_usd"), "cash_usd": tot("cash_usd"), "debt_usd": tot("debt_usd"),
                     "quarter": {"spending_usd": now[0], "spending_year_ago_usd": ago[0],
                                 "own_cash_usd": now[1], "own_cash_year_ago_usd": ago[1]},
                     "direction": words(now[0], ago[0], now[1], ago[1]) if ago[0] else None}
    spend = sum(f["spending_usd"] for f in firms)
    gap = sum(f["gap_usd"] for f in firms)
    return {"gap_usd": gap, "gap_before_advances_usd": sum(f["gap_before_advances_usd"] for f in firms),
            "spending_usd": spend, "share_of_spending": gap / spend if spend else None,
            "advances_usd": sum(f["advances_usd"] for f in firms),
            "covered": {k: sum(f["spending_usd"] for f in firms if f["covers"] == k) / spend if spend else None
                        for k in ("all", "part", "none")},
            "groups": groups, "firms": firms,
            "note": "Capital spending beyond own cash (operating cash flow less the rise in customers' advance "
                    "payments), summed over the firms that fall short, trailing four quarters. The need for "
                    "outside money, not a probability of a crash."}
