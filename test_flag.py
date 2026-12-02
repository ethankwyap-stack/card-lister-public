"""Synthetic regression cases; no private data or network."""
def test_flag_regressions(monkeypatch):
    import json, sqlite3, tempfile
    import price, review
    monkeypatch.setattr(price, "lookup", lambda card: {
        "name": card["name"], "number": card["number"],
        "set_name": card.get("set") or "Example Set", "variant": card["variant"],
        "market_price": 2.0, "tcg_url": None,
    })

    UNSURE = {
        "card": 16, "frames": [], "name": "Shadowhound", "set": "Example Set G",
        "number": "18", "heard": "ark9", "heard_number": "18", "heard_total": "108",
        "qty": 1, "variant": "normal", "unsure": True,
        "options": [{"name": "Emberhound", "set": "Example Set H", "number": "18"},
                    {"name": "Shadowhound", "set": "Example Set G", "number": "18"}],
    }

    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)

        db.execute("INSERT INTO flagged VALUES (?,?,?,?,?,?,?,?,?)",
                   ("a.mov", UNSURE["card"], UNSURE["heard"], UNSURE["heard_number"],
                    UNSURE["heard_total"], 1, "normal", None,
                    json.dumps(UNSURE["options"])))
        db.commit()

        # fix() must work on a connection nobody has prepared - that is what the
        # web handler hands it. Do it BEFORE flagged() sets the row factory.
        db2 = sqlite3.connect(f"{tmp}/t.db")
        try:
            review.fix(db2, "a.mov", 99, "Emberhound", "18", "Example Set H")
        except ValueError as e:
            assert "no such flagged card" in str(e), e
        print("ok: fix works on a fresh connection")

        fl = review.flagged(db)
        assert len(fl) == 1 and fl[0]["heard"] == "ark9", fl
        print("ok: the flagged card is kept, with what was heard")

        html = review.flag_html(db)
        assert "1 card(s) need you" in html, html
        assert "ark9" in html and "108" in html, html
        assert "Emberhound" in html and "Example Set H" in html, html
        print("ok: the page shows the heard words and the shortlist")

        added = review.fix(db, "a.mov", 16, "Emberhound", "18", "Example Set H")
        assert "Emberhound" in added
        assert review.flagged(db) == []
        got = db.execute("select name, set_name from cards").fetchall()
        assert got and got[0][0] == "Emberhound"

        assert review.flag_html(db) == "" or review.flagged(db), "clean run = no strip"
        print("ok: nothing flagged means the strip is not drawn")

    print("\nP6b PASS")


    # --- P6c: removing a card he added by mistake -------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)
        info = {"name": "Emberhound", "set_name": "Example Set I",
                "number": "1", "variant": "holofoil", "market_price": 9.0,
                "tcg_url": None}
        price.save(db, info, 1, None, "a.mov")
        key = price.key(info)
        assert db.execute("select count(*) from cards").fetchone()[0] == 1

        review.remove(db, key)
        assert db.execute("select count(*) from cards").fetchone()[0] == 0
        # the per-video record must go too, or the next price.py run brings it back
        assert db.execute("select count(*) from run_cards where card_key=?",
                          (key,)).fetchone()[0] == 0
        print("ok: a wrong card is removed, and its per-video count with it")

        try:
            review.remove(db, key)
        except ValueError as e:
            print(f"ok: removing it twice is refused ({e})")
        else:
            raise AssertionError("removing a missing card must raise")

    print("\nP6c PASS")


    # --- P6d: he picks the finish too -------------------------------------------
    # The ear gets "holo" wrong as often as the name, and typing "Tinling Holo" into
    # the name box searches for a card called "Tinling Holo", which does not exist.
    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)
        db.execute("INSERT INTO flagged VALUES (?,?,?,?,?,?,?,?,?)",
                   ("b.mov", 10, "aeron", "67", "159", 1, "reverseHolofoil", None,
                    "[]"))
        db.commit()

        html = review.flag_html(db)
        assert 'class=fvar' in html, html
        assert 'value="reverseHolofoil" selected' in html, "must default to what was heard"
        assert "plain" in html and "holo" in html, html
        print("ok: the flag row offers plain / holo / reverse holo")

        added = review.fix(db, "b.mov", 10, "Tinling", "87", None, "reverseHolofoil")
        got = db.execute("select variant from cards").fetchone()[0]
        assert got == "reverseHolofoil"
