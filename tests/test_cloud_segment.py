"""The vendor relabels segments; the Oracle feed once froze at FY2021 for ten weeks unnoticed."""
import pandas as pd
import pytest

from rot.collectors.fmp_revenue import CLOUD_SEGMENT, _assert_fresh, _segment_value
from rot.dials import _cloud_segment


def test_oracle_label_schemes_are_equivalent():
    sets = CLOUD_SEGMENT["ORCL"]
    assert _segment_value({"Cloud And License Business": 19965e6, "Hardware Business": 1.0}, sets) == 19965e6
    assert _segment_value({"Cloud": 11607e6, "Software": 5550e6, "Hardware": 1.0}, sets) == 17157e6
    assert _segment_value({"Cloud": 11607e6}, sets) is None  # half a scheme is not a value


def test_stale_segment_raises():
    _assert_fresh("x", "2026-11-30", today="2026-12-28")
    with pytest.raises(RuntimeError):
        _assert_fresh("x", "2021-05-31", today="2026-12-28")


def test_oracle_relabelled_quarters_reconcile_to_filed_year():
    v, kind = _cloud_segment("ORCL", pd.Timestamp("2025-06-30"))
    assert kind == "ttm" and abs(v - 49.230e9) < 5e6
