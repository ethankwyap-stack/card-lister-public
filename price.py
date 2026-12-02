#!/usr/bin/env python3
"""Look up TCGplayer market prices and store cards in cards.db.

Reads identified cards from results.json:
    [{"frame": "frames/card_0001.jpg", "name": "Pikachu",
      "set": "Base", "number": "58"}, ...]
"""
import hashlib, json, shutil, sqlite3, sys, time, urllib.parse, pathlib, subprocess

HERE = pathlib.Path(__file__).parent
DB = HERE / "cards.db"
CONDITIONS = json.loads((HERE / "conditions.json").read_text())
API = "https://api.pokemontcg.io/v2/cards"

FRAMES = HERE / "frames"
SOURCE = HERE / "video.txt"
CARDS = HERE / "cards"
THUMB_W = 160          # thumbnails that outlive scan.py wiping frames/

# card_key, not frame_path, is what makes a row unique. Every video restarts its
# frame numbering at card_0001.png, so keying on the frame silently overwrote
# video 1's cards with video 2's. Two copies of one card are one row, qty 2.
SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
  id INTEGER PRIMARY KEY,
  card_key TEXT UNIQUE,
  name TEXT, set_name TEXT, number TEXT, variant TEXT,
  qty INTEGER DEFAULT 1,
  condition TEXT DEFAULT 'Near Mint',
  market_price REAL, chosen_price REAL,
  frame_path TEXT,
  tcg_url TEXT,
  selected INTEGER DEFAULT 0,
  status TEXT DEFAULT 'unlisted',
  last_priced_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (fingerprint TEXT PRIMARY KEY, applied_at TEXT);
-- What each video contributed. A card's qty is the SUM of these, so redoing one
-- video replaces its own copies while leaving every other video's alone.
CREATE TABLE IF NOT EXISTS run_cards (
  source TEXT, card_key TEXT, qty INTEGER, PRIMARY KEY (source, card_key));
-- Cards the ear could not settle. Kept with WHAT IT HEARD and the shortlist it
-- was choosing between, so the review page can ask him instead of guessing.
CREATE TABLE IF NOT EXISTS flagged (
  source TEXT, card_num INTEGER, heard TEXT, number TEXT, total TEXT,
  qty INTEGER, variant TEXT, thumb TEXT, options TEXT,
  PRIMARY KEY (source, card_num))"""


def key(info):
    """One physical card design = one row. The finish is part of the identity."""
    return "|".join(str(info.get(k, "")).lower() for k in
                    ("name", "set_name", "number", "variant"))


def chosen(market, condition):
    return round(market * CONDITIONS[condition], 2)


def keep_thumb(src, card_key, folder=CARDS):
    """Copy one frame out of frames/ before the next scan.py run deletes it.

    Shrunk to THUMB_W wide: a raw 735x1026 crop is ~900 KB, so 1000 cards would
    be ~900 MB on disk and an unloadable review page. At 160px it is ~15 KB and
    still plenty to eyeball a card by.
    """
    folder.mkdir(exist_ok=True)
    dst = folder / (card_key.replace("|", "_").replace("/", "-") + ".png")
    try:
        from PIL import Image
        im = Image.open(src)
        im.thumbnail((THUMB_W, THUMB_W * 4))
        im.save(dst)
    except Exception:
        shutil.copyfile(src, dst)     # a photo at full size beats no photo
    return str(dst)


def save(db, info, qty=1, thumb=None, source=None):
    """Add or update one card. Repricing keeps the condition he already set."""
    k = key(info)
    row = db.execute("select qty, condition from cards where card_key=?",
                     (k,)).fetchone()
    have, cond = row if row else (0, "Near Mint")
    # A card whose first run hit an API failure arrives on the repeat run with
    # qty 0. It is still a real card he owns.
    qty = max(qty, 1) if row is None else qty
    if source is not None:
        db.execute("INSERT OR REPLACE INTO run_cards VALUES (?,?,?)",
                   (source, k, qty))
        have, qty = 0, db.execute(
            "select sum(qty) from run_cards where card_key=?", (k,)).fetchone()[0]
    db.execute(
        """INSERT INTO cards
           (card_key,name,set_name,number,variant,qty,condition,
            market_price,chosen_price,frame_path,tcg_url,last_priced_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(card_key) DO UPDATE SET
             qty=excluded.qty, market_price=excluded.market_price,
             chosen_price=excluded.chosen_price, tcg_url=excluded.tcg_url,
             frame_path=COALESCE(excluded.frame_path, cards.frame_path),
             last_priced_at=excluded.last_priced_at""",
        (k, info["name"], info["set_name"], info["number"], info["variant"],
         have + qty, cond, info["market_price"],
         chosen(info["market_price"], cond), thumb, info.get("tcg_url"),
         time.strftime("%Y-%m-%d")))
    db.commit()


class ApiDown(Exception):
    """The API failed, which is NOT the same as 'this card has no price'."""


def api_get(query, tries=4):
    """curl, not urllib: pokemontcg.io returns 403 to urllib's user-agent.

    It also throws sporadic 500/502s, so retry before believing a failure.
    """
    url = f"{API}?{urllib.parse.urlencode({'q': query, 'pageSize': '5'})}"
    for attempt in range(tries):
        r = subprocess.run(["curl", "-s", "--max-time", "20", url],
                           capture_output=True, text=True)
        try:
            return json.loads(r.stdout).get("data", [])
        except json.JSONDecodeError:
            time.sleep(2 ** attempt)          # 1s, 2s, 4s, 8s
    raise ApiDown(query)


def best_price(tcgplayer, want=None):
    """Price the variant he SAID. Guessing the dearest one overprices plain cards.

    Falls back to the dearest only when he said nothing, or when the set does
    not sell the finish he named.
    """
    prices = (tcgplayer or {}).get("prices") or {}
    if want and want in prices:
        p = prices[want]
        m = p.get("market") or p.get("mid") or p.get("low")
        if m:
            return want, m
    best = (None, 0.0)
    for variant, p in prices.items():
        m = p.get("market") or p.get("mid") or p.get("low")
        if m and m > best[1]:
            best = (variant, m)
    return best


def lookup(card):
    q = f'name:"{card["name"]}"'
    if card.get("number"):
        # he types "118/202" off the card, but the API wants bare "118"
        q += f' number:{card["number"].split("/")[0].lstrip("0") or "0"}'
    hits = api_get(q)
    if not hits:
        return None
    # prefer the hit whose set matches what the reader saw
    hit = next((h for h in hits if h["set"]["name"] == card.get("set")), hits[0])
    # Silence means a plain card, NOT "pick the dearest finish" — that priced
    # a 35c Fletchling as a $22 reverse holo.
    variant, market = best_price(hit.get("tcgplayer"),
                                 card.get("variant") or "normal")
    return {
        "name": hit["name"], "set_name": hit["set"]["name"], "number": hit["number"],
        "variant": variant, "market_price": market,
        "tcg_url": (hit.get("tcgplayer") or {}).get("url"),
    }


def keep_ledger_row(db, c, was_rows, src):
    """Restore this card's run_cards row after an API failure.

    Matches on name + bare number against the rows this video had before the
    run, so a set name the API spells differently cannot break it.
    """
    name = (c.get("name") or "").lower()
    num = str(c.get("number", "")).split("/")[0].lstrip("0").lower()
    for k, qty in was_rows.items():
        bits = k.split("|")
        if len(bits) == 4 and bits[0] == name and bits[2].lstrip("0") == num:
            db.execute("INSERT OR REPLACE INTO run_cards VALUES (?,?,?)",
                       (src, k, qty))
            return True
    return False


def drop_orphans(db, keys):
    """Remove the cards this video used to produce and no longer does.

    Scoped to `keys` - the card_keys this video accounted for BEFORE the rerun.
    A blanket sweep would also delete cards he fixed by hand on the review page,
    whose run_cards rows an earlier rerun had already cleared. Listed and sold
    rows are never touched.
    """
    for k in keys:
        db.execute("delete from cards where card_key=? and status='unlisted' "
                   "and card_key not in (select card_key from run_cards)", (k,))
    db.commit()


def main(results_file="results.json"):
    raw = pathlib.Path(results_file).read_text()
    cards = json.loads(raw)
    db = sqlite3.connect(DB)
    db.executescript(SCHEMA)

    # "Rerun later to price the API failures" must not double every count. The
    # same results.json applied twice reprices; it never adds copies again.
    fp = hashlib.sha256(raw.encode()).hexdigest()
    fresh = db.execute("select 1 from runs where fingerprint=?", (fp,)).fetchone() is None
    if not fresh:
        print("(seen this results.json before - repricing, not adding copies)")
    # Which video these results came from. Redoing one video must replace its
    # own copies, not add them again - re-running identify.py changes
    # results.json, so its fingerprint alone never catches that.
    src = SOURCE.read_text().strip() if SOURCE.exists() else None
    was = []
    if src:
        was_rows = dict(db.execute(
            "select card_key, qty from run_cards where source=?", (src,)).fetchall())
        was = list(was_rows)
        db.execute("DELETE FROM run_cards WHERE source=?", (src,))
        db.execute("DELETE FROM flagged WHERE source=?", (src,))

    added = skipped = failed = 0
    run_qty = {}   # same card said twice in one video, no "same" - sum, don't replace
    for c in cards:
        if c.get("unsure") or not c.get("name"):
            # Keep the photo and what was heard. A skipped card that vanishes is
            # a card he silently loses; flagged, it is one click to fix.
            shot = (c.get("frames") or [None])[0]
            thumb = (keep_thumb(FRAMES / shot, f"flag {src or 'x'} {c['card']}")
                     if shot and (FRAMES / shot).exists() else None)
            db.execute("INSERT OR REPLACE INTO flagged VALUES (?,?,?,?,?,?,?,?,?)",
                       (src, c["card"], c.get("heard"), c.get("heard_number"),
                        c.get("heard_total"), c.get("qty", 1),
                        c.get("variant", "normal"), thumb,
                        json.dumps(c.get("options") or [])))
            db.commit()
            print(f"  - FLAGGED for you: heard {c.get('heard')!r} "
                  f"#{c.get('heard_number')} of {c.get('heard_total')}")
            skipped += 1
            continue
        try:
            info = lookup(c)
        except ApiDown:
            # The card is still priced in `cards`; only its ledger row was just
            # deleted. Put it back, or every flaky run orphans a different card
            # and you have to loop price.py until a run happens to be clean.
            old = keep_ledger_row(db, c, was_rows, src)
            print(f"  ! API down, kept old price: {c.get('name')} "
                  f"{c.get('number')}" + ("" if old else " (no earlier row)"))
            failed += 1
            continue
        if not info or not info["market_price"]:
            print(f"  ? no price for {c.get('name')} {c.get('number')}")
            skipped += 1
            continue

        # Copy the photo out NOW. The next scan.py run deletes frames/.
        thumb = None
        shots = c.get("frames") or []
        if shots and (FRAMES / shots[0]).exists():
            thumb = keep_thumb(FRAMES / shots[0], key(info))

        this_entry = c.get("qty", 1) if (fresh or src) else 0
        k = key(info)
        qty = run_qty[k] = run_qty.get(k, 0) + this_entry if src else this_entry
        save(db, info, qty, thumb, src)
        added += this_entry
        many = f" x{this_entry}" if this_entry > 1 else ""
        print(f"  ${info['market_price']:>7.2f}  {info['name']} "
              f"({info['set_name']} {info['number']} {info['variant']}){many}")
        time.sleep(0.2)   # ponytail: crude rate limit; free tier is 1000/day anyway

    # A rerun that no longer produces a card must not leave the old row behind
    # with its old qty - a parse fix turned a ghost "Weepinbell" back into a
    # Beldum and the Weepinbell stayed. Listed/sold rows are never touched.
    # Never on a failed run: a card the API refused was not re-saved, so it has
    # no run_cards row and a sweep would DELETE it. A failure must never lose a
    # card - rerun price.py when the API is back and the sweep runs then.
    if not failed:
        drop_orphans(db, was)

    db.execute("INSERT OR IGNORE INTO runs VALUES (?,?)",
               (fp, time.strftime("%Y-%m-%d")))
    db.commit()

    total = db.execute("select count(*), coalesce(sum(qty),0), "
                       "coalesce(sum(chosen_price*qty),0) from cards").fetchone()
    print(f"\n{added} copies priced, {skipped} flagged for you, {failed} API failures")
    print(f"{DB.name} now holds {total[0]} kinds, {total[1]} cards, "
          f"${total[2]:.2f} at Near Mint")
    if skipped:
        print(f"  {skipped} card(s) need you - open the review page to fix them")
    if failed:
        print("  rerun later to price the API failures; nothing was lost")


if __name__ == "__main__":
    main(*sys.argv[1:2])
