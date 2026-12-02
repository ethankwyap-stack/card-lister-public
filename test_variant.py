"""Synthetic regression cases; no private data or network."""
def test_variant_regressions():
    import listen


    def words(s):
        return [{"word": w, "start": float(i), "end": i + 0.9}
                for i, w in enumerate(s.split())]


    def check(said, want):
        got = [(u["name"], u["number"], u.get("qty", 1), u.get("variant"))
               for u in listen.utterances(words(said))]
        assert got == want, f"\n  said: {said}\n  got:  {got}\n  want: {want}"
        print("ok:", said)


    # say nothing -> a plain card.
    check("examplemon $121 out of $202", [("examplemon", "121", 1, "normal")])

    # "reverse holo" before the name.
    check("reverse holo examplemon $121 out of $202",
          [("examplemon", "121", 1, "reverseHolofoil")])

    # "reverse" on its own means the same thing.
    check("reverse examplemon $121 out of $202",
          [("examplemon", "121", 1, "reverseHolofoil")])

    # plain "holo".
    check("holo examplemon $121 out of $202",
          [("examplemon", "121", 1, "holofoil")])

    # Whisper often writes "holo" as "hollow".
    check("reverse hollow examplemon $121 out of $202",
          [("examplemon", "121", 1, "reverseHolofoil")])

    # the variant belongs to ONE card only; it must not leak to the next.
    check("holo examplemon $121 out of $202 inkling $86 out of $202",
          [("examplemon", "121", 1, "holofoil"), ("inkling", "86", 1, "normal")])

    # variants and duplicates work together.
    check("reverse holo examplemon $121 out of $202 same three",
          [("examplemon", "121", 3, "reverseHolofoil")])

    print("\nP3f PASS")


    # --- price.py must use the variant he said, not the dearest one ---
    import price

    SHOP = {"prices": {"normal": {"market": 0.25},
                       "reverseHolofoil": {"market": 3.10},
                       "holofoil": {"market": 9.00}}}

    assert price.best_price(SHOP, "normal") == ("normal", 0.25)
    assert price.best_price(SHOP, "reverseHolofoil") == ("reverseHolofoil", 3.10)
    # said a finish this set does not sell -> fall back, do not crash
    assert price.best_price(SHOP, "1stEditionHolofoil")[1] == 9.00
    # said nothing -> old behaviour
    assert price.best_price(SHOP)[1] == 9.00
    print("ok: price.best_price honours the spoken variant")
