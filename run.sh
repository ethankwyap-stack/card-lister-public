#!/bin/bash
# One letter, one command:  ./run.sh video/a.mov
# ponytail: bash, not a Python runner - it is four calls in a row.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: ./run.sh video/a.mov"; exit 1; }
[ -f "$1" ] || { echo "no such video: $1"; exit 1; }
PY=${PYTHON:-python3}

echo "== 1/4 scan (this is the slow one)"; "$PY" scan.py "$1"
echo "== 2/4 listen";                      "$PY" listen.py "$1"
echo "== 3/4 identify";                    "$PY" identify.py
echo "== 4/4 price";                       "$PY" price.py
echo
echo "DONE. Photos are safe in cards/ - you can film the next letter."
"$PY" - <<'PY'
import sqlite3
db = sqlite3.connect("cards.db")
n, v = db.execute("select count(*), round(sum(qty*chosen_price),2) from cards").fetchone()
print(f"cards.db now holds {n} cards, worth ${v}")
PY
