"""Synthetic regression cases; no private data or network."""
def test_ledger_regressions():
    import sqlite3, price

    db = sqlite3.connect(":memory:")
    db.executescript(price.SCHEMA)

    was_rows = {"ironling|example set f|88|normal": 4,
                "moonling|example set f|62|normal": 7}

    # the run has already deleted the rows; the API then fails on Ironling
    card = {"name": "Ironling", "set": "Example Set F", "number": "088/159"}
    assert price.keep_ledger_row(db, card, was_rows, "sample-video.mov") is True
    row = db.execute("select card_key, qty from run_cards").fetchone()
    assert row == ("ironling|example set f|88|normal", 4), row

    # a card with no earlier row says so instead of inventing one
    assert price.keep_ledger_row(
        db, {"name": "Mindling", "number": "SM77"}, was_rows, "sample-video.mov") is False
    assert db.execute("select count(*) from run_cards").fetchone()[0] == 1

    print("P3m OK - an API failure keeps the ledger row")
