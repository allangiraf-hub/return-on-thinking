"""Every firm in the universe must land in a bucket the dials actually read (v5.2.2)."""
from rot.dials import CP_FIRMS
from rot.universe import load_universe

KNOWN = {"hyperscaler", "neocloud"}


def test_fields_carry_no_blanks():
    uni = load_universe()
    for col in ("ticker", "bucket"):
        assert (uni[col] == uni[col].str.strip()).all()


def test_every_cp_firm_is_a_capital_holder():
    """Revenue in the numerator without cost in the denominator is the fault this guards."""
    uni = load_universe().set_index("ticker")
    for tk in CP_FIRMS:
        assert uni.loc[tk, "bucket"] in KNOWN, tk
