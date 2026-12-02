"""Synthetic regression cases; no private data or network."""
def test_identify_regressions():
    import identify

    REF = [{"name": "Lumicune", "set": "Example Set E", "number": "14", "total": "64"},
           {"name": "Twigling", "set": "Example Set F", "number": "14", "total": "159"}]

    said = {"name": "lumicune", "number": "14", "total": "30"}
    pool, name = identify.by_voice(said, REF)
    assert name == "Lumicune" and len(pool) == 1, (pool, name)
    assert identify.wrong_total(said, pool[0]), "14/30 is not 14/64 - must flag"
    print("ok: a total that matches no card flags it")

    ok = {"name": "lumicune", "number": "14", "total": "64"}
    assert not identify.wrong_total(ok, identify.by_voice(ok, REF)[0][0])
    print("ok: the right total does not flag")

    silent = {"name": "lumicune", "number": "14", "total": None}
    assert not identify.wrong_total(silent, identify.by_voice(silent, REF)[0][0])
    print("ok: no total said, nothing to disagree with")

    print("\nP3j PASS")
