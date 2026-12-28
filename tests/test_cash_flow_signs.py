"""Cash burn must survive the collectors, and a year must be a year (v5.3)."""
import pandas as pd
import pytest

from rot import seriesio
from rot.collectors.edgar import signed_quarters
from rot.collectors.fmp import _signed


def _raw(ends, vals, start="2025-01-01"):
    return pd.DataFrame({"start": pd.to_datetime([start] * len(ends)), "end": pd.to_datetime(ends), "val": vals,
                         "form": ["10-Q"] * len(ends), "filed": pd.to_datetime(ends)})


def test_burn_quarter_is_kept():
    q = signed_quarters(_raw(["2025-03-31", "2025-06-30", "2025-09-30"], [61.0, -190.0, 1499.0]))
    assert list(q["usd"]) == [61.0, -251.0, 1689.0]


def test_annual_lump_is_not_a_quarter():
    assert signed_quarters(_raw(["2025-12-31"], [100.0])).empty


def test_vendor_signs():
    assert _signed("ocf", -273) == -273 and _signed("capex", -10) == 10 and _signed("debt_issued", -5) == 0


@pytest.mark.parametrize("dates,ok", [(["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"], True),
                                      (["2025-09-30", "2026-03-31", "2026-06-30", "2026-09-30"], False)])
def test_trailing_year_needs_consecutive_quarters(monkeypatch, dates, ok):
    df = pd.DataFrame({"date": pd.to_datetime(dates), "value": [1.0] * 4})
    monkeypatch.setattr(seriesio, "read_series", lambda sid: df)
    assert (seriesio.trailing_year("X", "ocf") == 4.0) if ok else (seriesio.trailing_year("X", "ocf") is None)


def test_no_firm_loses_its_burn_quarters():
    for sid in ("edgar_crwv_ocf_q", "edgar_apld_ocf_q", "fmp_nbis_ocf_q"):
        assert (seriesio.read_series(sid)["value"] < 0).any(), sid


def test_edge_is_measured_at_every_past_quarter():
    """F must never read zero at the edge merely because no neocloud had four quarters on file."""
    from rot.fragility import _ext_share
    from rot.universe import load_universe
    uni = load_universe()
    edge = uni[uni.bucket == "neocloud"].ticker.tolist()
    for q in pd.date_range("2023-12-31", "2026-09-30", freq="QE"):
        assert _ext_share(edge, asof=q) is not None, q


def test_nebius_starts_after_yandex():
    for c in ("capex", "ocf", "debt_issued"):
        assert (seriesio.read_series(f"fmp_nbis_{c}_q")["date"] >= "2024-07-01").all()
