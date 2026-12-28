"""CI gate: curated files must satisfy their schemas; ledger rows must cite."""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import pandas as pd

from .config import CURATED, ROOT

LEDGER = CURATED / "ledger.csv"
SCHEMA = json.loads((ROOT / "schemas" / "ledger.schema.json").read_text())
URL_PATTERN = re.compile(SCHEMA["properties"]["primary_source_url"]["pattern"])


def check_ledger() -> list[str]:
    errors = []
    if not LEDGER.exists():
        return errors
    with open(LEDGER) as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            for field in SCHEMA["required"]:
                if not row.get(field):
                    errors.append(f"ledger.csv line {i}: missing {field}")
            url = row.get("primary_source_url", "")
            if url and not URL_PATTERN.match(url):
                errors.append(f"ledger.csv line {i}: primary_source_url not an allowed primary domain: {url}")
            if row.get("instrument") and row["instrument"] not in SCHEMA["properties"]["instrument"]["enum"]:
                errors.append(f"ledger.csv line {i}: bad instrument {row['instrument']}")
    return errors


AI_REV = CURATED / "ai_revenue.csv"
AI_METRICS = {"ai_arr", "cloud_segment_run_rate", "cloud_segment_revenue", "neocloud_total_revenue", "ai_bookings", "ai_silicon_run_rate",
              "supply_side_context", "lab_arr", "contracted_arr", "ecosystem_total"}
AI_BASIS = {"realized", "contracted", "guidance", "third_party", "triangulation"}


def check_ai_revenue() -> list[str]:
    errors = []
    if not AI_REV.exists():
        return errors
    with open(AI_REV) as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            for field in ("ticker", "entity", "call_date", "metric", "value_usd_low", "sentence", "tier"):
                if not row.get(field):
                    errors.append(f"ai_revenue.csv line {i}: missing {field}")
            if row.get("metric") and row["metric"] not in AI_METRICS:
                errors.append(f"ai_revenue.csv line {i}: bad metric {row['metric']}")
            if row.get("basis") and row["basis"] not in AI_BASIS:
                errors.append(f"ai_revenue.csv line {i}: bad basis {row['basis']}")
            if row.get("tier") not in {"T1", "T2", "T3"}:
                errors.append(f"ai_revenue.csv line {i}: bad tier {row.get('tier')}")
    return errors


LOANS = CURATED / "loans.csv"
LOAN_FIELDS = ("id", "what", "amount_usd", "drawn", "payer", "claim", "source_url", "as_of")


def check_loans() -> list[str]:
    """The table of who repays the lenders: every cell filled ("Not disclosed" is an answer), every row in the ledger."""
    if not LOANS.exists():
        return []
    with open(LEDGER) as f:
        known = {r["id"] for r in csv.DictReader(f)}
    out = []
    with open(LOANS) as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            out += [f"loans.csv line {i}: missing {k}" for k in LOAN_FIELDS if not (row.get(k) or "").strip()]
            if row.get("id") not in known:
                out.append(f"loans.csv line {i}: {row.get('id')} is not in the ledger")
            if row.get("source_url") and not URL_PATTERN.match(row["source_url"]):
                out.append(f"loans.csv line {i}: source_url not an allowed primary domain")
    return out


def check_building_bonds() -> list[str]:
    from . import building_bonds as bb
    if not bb.FILE.exists():
        return []
    raw = pd.read_csv(bb.FILE)
    empty = [f"building_bonds.csv: {r.id} has an empty cell" for r in raw.drop(columns="note").itertuples() if any(pd.isna(x) for x in r)]
    if empty:
        return empty
    out = [f"building_bonds.csv: {r.id} source_url not an allowed primary domain" for r in raw.itertuples() if not URL_PATTERN.match(r.source_url)]
    return out + [f"building_bonds.csv: {i} is in the ledger and looks like one of these bonds; add its terms" for i in bb.missing()]


def errors() -> list[str]:
    return check_ledger() + check_ai_revenue() + check_loans() + check_building_bonds()


def main() -> None:
    found = errors()
    for e in found:
        print(f"::error::{e}")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
