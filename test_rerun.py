"""Synthetic regression cases; no private data or network."""
def test_rerun_regressions():
    import pathlib, sqlite3, tempfile
    import price

    INFO = {"name": "Tinling", "set_name": "Example Set J", "number": "109",
            "variant": "normal", "market_price": 0.16, "tcg_url": None}


    def qty(db):
        return db.execute("select qty from cards where card_key=?",
                          (price.key(INFO),)).fetchone()[0]


    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)

        price.save(db, INFO, 3, None, "a.mov")
        assert qty(db) == 3, qty(db)
        print("ok: first pass of a.mov -> 3")

        price.save(db, INFO, 3, None, "a.mov")
        assert qty(db) == 3, qty(db)
        print("ok: same video again -> still 3, not 6")

        price.save(db, INFO, 2, None, "b.mov")
        assert qty(db) == 5, qty(db)
        print("ok: a different video adds -> 5")

        db.execute("DELETE FROM run_cards WHERE source=?", ("a.mov",))
        price.save(db, INFO, 4, None, "a.mov")
        assert qty(db) == 6, qty(db)
        print("ok: a.mov recounted at 4 -> 6, b.mov untouched")

    print("\nP3g PASS")


    # P3i - a card that a rerun no longer produces must not linger with its old
    # qty. A parse fix turned a ghost "Weepinbell" back into a Boltling, but the
    # Weepinbell row stayed in cards.db because only its run_cards rows were cut.
    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)

        price.save(db, INFO, 3, None, "a.mov")
        db.execute("DELETE FROM run_cards WHERE source=?", ("a.mov",))   # rerun
        price.drop_orphans(db, [price.key(INFO)])                        # no re-save
        assert db.execute("select count(*) from cards").fetchone()[0] == 0
        print("ok: a card no longer heard is removed")

        price.save(db, INFO, 3, None, "a.mov")
        db.execute("update cards set status='listed'")
        db.execute("DELETE FROM run_cards WHERE source=?", ("a.mov",))
        price.drop_orphans(db, [price.key(INFO)])
        assert db.execute("select count(*) from cards").fetchone()[0] == 1
        print("ok: a card already LISTED is never removed")

        # a card this video never produced is left alone, even with no run_cards row
        db.execute("update cards set status='unlisted'")
        price.drop_orphans(db, ["someone|else|1|normal"])
        assert db.execute("select count(*) from cards").fetchone()[0] == 1
        print("ok: another video's hand-fixed card is never removed")

    print("\nP3i PASS")


    # P3k - the SAME card said twice in one video with no "same" ("Jirachi... 126
    # out of 182... Jirachi... 126 out of 182.") must count as 2, not 1. price.py's
    # main() loop now passes save() the running total for a card_key within one
    # run, not each entry's own qty - this proves that running total lands right.
    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)

        run_qty = {}
        for _ in range(2):   # two results.json entries, same card, same video
            k = price.key(INFO)
            q = run_qty[k] = run_qty.get(k, 0) + 1
            price.save(db, INFO, q, None, "c.mov")
        assert qty(db) == 2, qty(db)
        print("ok: same card said twice with no 'same' -> 2, not 1")

    print("\nP3k PASS")
