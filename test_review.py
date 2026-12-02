#!/usr/bin/env python3
"""P6 — the review page. Run: python3 test_review.py
No network, no browser: drives the page's own functions."""
import sqlite3, tempfile, pathlib
import price, review

ROW = {"name": "Examplemon", "set_name": "Example Set C", "number": "121",
       "variant": "normal", "market_price": 10.00, "tcg_url": "u"}

with tempfile.TemporaryDirectory() as tmp:
    db = sqlite3.connect(f"{tmp}/t.db")
    db.executescript(price.SCHEMA)
    price.save(db, ROW, qty=2, thumb=None)
    price.save(db, dict(ROW, name="Handling", market_price=1.00), qty=1, thumb=None)
    k = price.key(ROW)

    # --- the P5 promise, now driven from the page ---
    assert review.edit(db, k, "condition", "Lightly Played") == 8.50
    got = db.execute("select condition, chosen_price from cards where card_key=?",
                     (k,)).fetchone()
    assert got == ("Lightly Played", 8.50), got
    print("ok: the condition dropdown reprices the card")

    # --- ticking a card to sell sticks ---
    review.edit(db, k, "selected", 1)
    assert db.execute("select selected from cards where card_key=?", (k,)).fetchone()[0] == 1
    print("ok: the sell checkbox is saved")

    # --- a bad field must not reach the SQL ---
    try:
        review.edit(db, k, "chosen_price; drop table cards", 1)
        raise AssertionError("a made-up column was accepted")
    except ValueError:
        print("ok: an unknown column is refused, not run")

    # --- he sorts his cards A-Z, so the page must too ---
    names = [r["name"] for r in review.rows(db)]
    assert names == sorted(names), names
    print("ok: cards come out in alphabetical order")

    # --- the page renders every card and its total ---
    html = review.page(db)
    assert "Examplemon" in html and "Handling" in html
    assert "x2" in html, "qty not shown"
    print("ok: the page shows every card")

    # --- P6f: finish filter + price sort controls exist and rows carry the finish ---
    assert 'id=fin' in html and 'data-variant="normal"' in html, "no finish filter"
    assert 'id=order' in html and 'value=hi' in html, "no price sort"
    print("ok: finish filter and high/low sort are on the page")

    # --- P6e: the +/- buttons change qty, and a video rerun keeps it ---
    B = dict(ROW, name="Boltling")
    bk = price.key(B)
    price.save(db, B, qty=2, thumb=None, source="v1")
    assert review.set_qty(db, bk, 3) == 3
    db.execute("delete from run_cards where source='v1'")   # what a rerun does
    price.save(db, B, qty=2, thumb=None, source="v1")
    got = db.execute("select qty from cards where card_key=?", (bk,)).fetchone()[0]
    assert got == 3, f"rerun undid the hand count: {got}"
    for bad in (0, -1, "x"):
        try:
            review.set_qty(db, bk, bad)
            raise AssertionError(f"qty {bad!r} was accepted")
        except ValueError:
            pass
    print("ok: +/- sets qty, a rerun keeps it, and qty never drops below 1")

print("\nP6 PASS")


# --- P6d: the page's JavaScript must actually parse --------------------------
# The page is built by an f-string, so a "\n" written in the Python source
# becomes a REAL newline inside a JS string literal and kills the whole script.
# Every button on the page then does nothing, silently. node --check catches it.
def test_script_parses():
    import re, shutil, subprocess, sqlite3, tempfile
    node = shutil.which("node")
    if not node:
        print("skip: no node, cannot syntax-check the page script")
        return
    with tempfile.TemporaryDirectory() as tmp:
        db = sqlite3.connect(f"{tmp}/t.db")
        db.executescript(price.SCHEMA)
        html = review.page(db)
    js = re.search(r"<script>(.*)</script>", html, re.S).group(1)
    f = pathlib.Path(tmp := tempfile.mkstemp(suffix=".js")[1])
    f.write_text(js)
    r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"the page's JavaScript does not parse:\n{r.stderr}"
    print("ok: the page's JavaScript parses")


test_script_parses()
