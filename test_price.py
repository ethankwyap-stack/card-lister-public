"""Synthetic regression cases; no private data or network."""
def test_price_regressions():
    import json, pathlib, sqlite3, tempfile
    import price

    # --- chosen price follows the condition ---
    assert price.chosen(10.00, "Near Mint") == 10.00
    assert price.chosen(10.00, "Lightly Played") == 8.50   # the P5 promise
    assert price.chosen(10.00, "Damaged") == 4.00
    print("ok: condition multiplies the market price")

    # --- one card identity = one row, even across videos ---
    CARD = {"name": "Examplemon", "set_name": "Example Set C", "number": "121",
            "variant": "normal", "market_price": 0.30, "tcg_url": "u"}

    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)

        price.save(db, CARD, qty=2, thumb=None)
        price.save(db, CARD, qty=3, thumb=None)          # a later video, same card
        rows = db.execute("select qty, chosen_price from cards").fetchall()
        assert rows == [(5, 0.30)], rows
        print("ok: the same card seen in two videos is one row, qty 5")

        # a different finish is a DIFFERENT card, priced on its own
        holo = dict(CARD, variant="reverseHolofoil", market_price=3.10)
        price.save(db, holo, qty=1, thumb=None)
        assert db.execute("select count(*) from cards").fetchone()[0] == 2
        print("ok: reverse holo is its own row")

        # repricing keeps the condition he set and recomputes from the new market
        db.execute("update cards set condition='Lightly Played' where variant='normal'")
        price.save(db, dict(CARD, market_price=1.00), qty=0, thumb=None)
        got = db.execute(
            "select qty, market_price, chosen_price from cards where variant='normal'"
        ).fetchone()
        assert got == (5, 1.00, 0.85), got
        print("ok: a reprice keeps condition and qty, updates both prices")

        # --- thumbnails outlive scan.py wiping frames/ ---
        shot = pathlib.Path(tmp) / "one.png"
        shot.write_bytes(b"PNG-ish")
        kept = price.keep_thumb(shot, price.key(CARD), pathlib.Path(tmp) / "cards")
        assert pathlib.Path(kept).read_bytes() == b"PNG-ish"
        print("ok: the card photo is copied out of frames/")

    print("\nP5 PASS")

    # A card with no variant recorded is PLAIN, never the dearest finish.
    SHOP = {"prices": {"normal": {"market": 0.35},
                       "reverseHolofoil": {"market": 22.09}}}
    assert price.best_price(SHOP, "normal") == ("normal", 0.35)
    print("ok: no variant said -> normal price, not the dearest")

    # He types the number off the card, "118/202" - the API wants bare "118".
    # Fix box on the review page passes it straight through; lookup must strip it.
    seen_q = {}
    orig_api_get = price.api_get
    price.api_get = lambda q, **k: (seen_q.setdefault("q", q), [])[1]
    price.lookup({"name": "Example Stripe", "number": "118/202"})
    price.api_get = orig_api_get
    assert "number:118" in seen_q["q"] and "/" not in seen_q["q"], seen_q
    print("ok: a slash-formatted number is stripped before the API call")
