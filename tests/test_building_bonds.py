import pytest

from rot import building_bonds as bb


def test_yield():
    assert bb.yield_at_issue(7.0, 100) == pytest.approx(7.0, abs=1e-6)
    assert bb.yield_at_issue(6.75, 98) == pytest.approx(7.23, abs=0.01)
    assert bb.yield_at_issue(8.5, 95.607) > 9.5


def test_table_is_complete():
    df = bb.load()
    assert len(df) >= 9 and (df["premium_pct"] > 0).all()
    assert bb.missing() == []
