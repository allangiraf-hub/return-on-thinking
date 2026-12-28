"""Direction words on US shale producers, 2012-2019: does "in retreat" appear when the boom broke?

Input: data/curated/shale_check.csv, quarterly group totals added up from company cash flow
statements (Financial Modeling Prep). Six firms: Devon, APA, Range, SM, Comstock, EQT; then each left
out in turn, and with Chesapeake (whose vendor history looks incomplete) and Antero added.
Run: PYTHONPATH=src python scripts/shale_check.py
"""
import pandas as pd

from rot.gap import words

d = pd.read_csv("data/curated/shale_check.csv", parse_dates=["quarter"])
for name, g in d.groupby("sample", sort=False):
    g = g.set_index("quarter")
    c, o = g["capital_spending_usd_m"], g["operating_cash_usd_m"]
    r = {q: words(c[q], c[p], o[q], o[p]) for q in g.index
         if (p := q - pd.offsets.MonthEnd(12)) in g.index and q >= pd.Timestamp("2012-12-31")}
    ret = [q.strftime("%Y-%m") for q, w in r.items() if w == "in retreat"]
    before = [q for q in ret if q < "2015"]
    print(f"{name:24s} first retreat after 2014: {next(q for q in ret if q > '2014-09')}; before 2015: {before or 'none'}")
