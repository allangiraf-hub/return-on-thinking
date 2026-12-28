"""CLI: python -m rot.cli {weekly|ticker|<collector>}"""
from __future__ import annotations

import sys
import traceback

from .collectors import census_c30, damodaran, edgar, edgar_debt, eia, fmp, fmp_revenue, fred, treasury, vastai
from . import backfill as backfill_mod, datapackage, gap, mapviz, supplier, ticker, validate_curated

COLLECTORS = {
    "edgar": edgar.run,
    "edgar_debt": edgar_debt.run,
    "fred": fred.run,
    "treasury": treasury.run,
    "fmp": fmp.run,
    "fmp_revenue": fmp_revenue.run,
    "fmp_funding": fmp.run_funding,
    "eia": eia.run,
    "vastai": vastai.run,
    "damodaran": damodaran.run,
    "census_c30": census_c30.run,
}


def weekly() -> int:
    """Run all collectors; a single dead source must not kill the run
    (the canary reports it), but the job exits nonzero so CI flags it."""
    failures = []
    for name, fn in COLLECTORS.items():
        try:
            written = fn()
            print(f"[ok] {name}: {written}")
        except Exception:
            failures.append(name)
            print(f"[FAIL] {name}")
            traceback.print_exc()
    try:
        mapviz.assemble()
        print('[ok] dials + map assembled')
    except Exception:
        print('[FAIL] assemble'); traceback.print_exc(); failures.append('assemble')
    try:
        print('[ok] trajectory:', backfill_mod.backfill())
    except Exception:
        print('[FAIL] backfill'); traceback.print_exc(); failures.append('backfill')
    holes = gap.missing_advances()
    if holes:
        print('[FAIL] advance payments missing, read them by hand into cash_flow_fill.csv:', holes)
        failures.append('advances')
    zeros = gap.missing_interest()
    if zeros:
        print('[FAIL] interest shown as zero, read it from the filing into cash_flow_fill.csv:', zeros)
        failures.append('interest')
    lag = gap.stale_debt()
    if lag:
        print('[FAIL] filed debt lags the vendor, whose total leaves lines out:', lag)
        failures.append('filed_debt')
    bad = validate_curated.errors()
    if bad:
        print('[FAIL] curated files:', bad)
        failures.append('curated')
    old = supplier.stale()
    if old:
        print('[FAIL] supplier_support.csv is a filing cycle behind, read the latest reports:', old)
        failures.append('supplier_support')
    datapackage.build()
    print(f"[ok] ticker built; failures: {failures or 'none'}")
    return 1 if failures else 0


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "weekly"
    if cmd == "weekly":
        raise SystemExit(weekly())
    if cmd == "assemble":
        print(mapviz.assemble())
        return
    if cmd == "backfill":
        print(backfill_mod.backfill())
        return
    if cmd == "ticker":
        ticker.build()
        return
    if cmd in COLLECTORS:
        print(COLLECTORS[cmd]())
        return
    raise SystemExit(f"unknown command {cmd!r}; options: weekly, ticker, {', '.join(COLLECTORS)}")


if __name__ == "__main__":
    main()
