from rot import supplier


def test_support_totals():
    s = supplier.support()
    r = {x["supplier"]: x for x in s["suppliers"]}
    assert r["Nvidia"]["guaranteed"] == 118.0e9      # 10-Q table of maximum gross exposure
    assert r["Amazon"]["paid"] == 60e9
    assert s["guaranteed_in_force_usd"] <= s["total"]["guaranteed"]
    for k in s["total"]:
        assert s["to_two_labs"][k] <= s["total"][k]


def test_stale_alarm():
    assert supplier.stale("2026-12-28") == []
    assert any(x.startswith("Nvidia") for x in supplier.stale("2027-06-30"))
