"""Step 6 — reprice every LISTED card and say what moved.

Runs on GitHub Actions once a week, because a LaunchAgent does not run with
the Mac lid shut. Only touches rows with status='listed'; unlisted cards are
still being sorted and must not change under him.

Stdlib only. The price lookup is injected so the tests never touch the network.
"""
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import urllib.parse

import price

HERE = pathlib.Path(__file__).parent
DB = HERE / "cards.db"

# Below this a "move" is rounding noise, not news.
MIN_MOVE = 0.05


def run(db_path=DB, lookup=None, min_move=MIN_MOVE):
    """Reprice the listed rows. Returns the list of real moves."""
    lookup = lookup or price.lookup
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    moves = []
    try:
        rows = db.execute("SELECT * FROM cards WHERE status='listed' "
                          "ORDER BY name COLLATE NOCASE").fetchall()
        for row in rows:
            try:
                info = lookup(dict(row))
            except price.ApiDown:
                # A failed call is NOT "this card is worthless". Leave it alone.
                print(f"  ! api down for {row['name']}, kept {row['market_price']}")
                continue
            market = (info or {}).get("market_price")
            if not market:
                continue
            was = row["market_price"] or 0.0
            if abs(market - was) < min_move:
                continue
            mine = price.chosen(market, row["condition"])
            db.execute("UPDATE cards SET market_price=?, chosen_price=?, "
                       "last_priced_at=datetime('now') WHERE card_key=?",
                       (market, mine, row["card_key"]))
            moves.append({"name": row["name"], "set_name": row["set_name"],
                          "was": was, "now": market, "yours": mine})
        db.commit()
    finally:
        db.close()
    return moves


def message(moves):
    lines = [f"Card prices moved ({len(moves)}):"]
    for m in moves:
        arrow = "up" if m["now"] > m["was"] else "down"
        lines.append(f"{m['name']} ({m['set_name']}) {arrow} "
                     f"${m['was']:.2f} -> ${m['now']:.2f}, "
                     f"list at ${m['yours']:.2f}")
    return "\n".join(lines)


def telegram(text, token=None, chat_id=None):
    """Send via curl. Returns False when it is not configured, not an error."""
    token = token or os.environ.get("TELEGRAM_TOKEN")
    chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("(no TELEGRAM_TOKEN / TELEGRAM_CHAT_ID - printing instead)")
        print(text)
        return False
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text})
    r = subprocess.run(
        ["curl", "-s", "--max-time", "20", "-d", body,
         f"https://api.telegram.org/bot{token}/sendMessage"],
        capture_output=True, text=True)
    ok = '"ok":true' in r.stdout
    if not ok:
        print(f"telegram failed: {r.stdout[:200]}")
    return ok


def main():
    moves = run()
    if not moves:
        print("No listed cards moved.")
        return 0
    text = message(moves)
    print(text)
    telegram(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
