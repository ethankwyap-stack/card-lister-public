"""Step 8 — daily "what is popular on TCGplayer" watch.

TCGplayer has NO free public API (their developer program is closed to new
signups), so this calls the JSON endpoint their own website calls. That makes it
a scrape: it WILL break when they change it, so every failure is loud.

Each card found is pushed to a Google Sheet through an Apps Script web app,
which owns the de-duplication: one row per card forever, updated in place when
the card trends again. Telegram only ever announces the genuinely new ones.

Stdlib only, so GitHub Actions needs no pip install. Every fetch shells out to
curl for the same reason price.py does — urllib gets 403 from these hosts.
"""
import json
import os
import subprocess
import sys

import reprice

ENDPOINT = "https://mp-search-api.tcgplayer.com/v1/search/request?q=&isList=false"
PRODUCT_URL = "https://www.tcgplayer.com/product/"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# How many to take from each list. 24 is what their own grid asks for.
SIZE = 24
# The cheap list is all 20-cent commons, so a second pass filters to real money.
MIN_PRICE = 5


class ScrapeBroke(Exception):
    """The endpoint changed shape, refused us, or returned nothing."""


def body(min_price=None, size=SIZE):
    """The exact payload their site sends. `sales_synonym_v2` IS the ranking.

    Do not add a top-level `sort` block and do not use `sales_dismax` — that
    combination returns HTTP 500.
    """
    return {
        "algorithm": "sales_synonym_v2",
        "from": 0,
        "size": size,
        "filters": {
            "term": {"productLineName": ["pokemon"]},
            "range": {"marketPrice": {"gte": min_price}} if min_price else {},
            "match": {},
        },
        "listingSearch": {
            "context": {"cart": {}},
            "filters": {
                "term": {"sellerStatus": "Live", "channelId": 0},
                "range": {"quantity": {"gte": 1}},
                "exclude": {"channelExclusion": 0},
            },
        },
        "context": {"cart": {}, "shippingCountry": "US"},
        "settings": {"useFuzzySearch": True, "didYouMean": {}},
        "sort": {},
    }


def _curl(payload):
    r = subprocess.run(
        ["curl", "-s", "--max-time", "30", "-X", "POST", ENDPOINT,
         "-H", "Content-Type: application/json",
         "-H", "Origin: https://www.tcgplayer.com",
         "-H", "Referer: https://www.tcgplayer.com/",
         "-A", UA, "-d", payload],
        capture_output=True, text=True)
    return r.stdout


def fetch(min_price=None, size=SIZE, runner=None):
    """Return the raw result rows. Raises ScrapeBroke rather than returning []."""
    runner = runner or _curl
    raw = runner(json.dumps(body(min_price, size)))
    try:
        rows = json.loads(raw)["results"][0]["results"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise ScrapeBroke(f"unreadable response ({e}): {str(raw)[:200]!r}")
    if not rows:
        raise ScrapeBroke("endpoint answered with zero cards")
    return rows


def rank(rows):
    """Keep singles only, numbered 1..n.

    An EMPTY `rarityName` is what marks sealed product — Elite Trainer Boxes and
    Booster Packs come back with `sealed: false`, so that flag cannot be trusted
    on its own. Code Cards are filler and go too.
    """
    out = []
    for row in rows:
        rarity = row.get("rarityName")
        if row.get("sealed") or not rarity or rarity == "Code Card":
            continue
        pid = str(int(row["productId"]))
        out.append({
            "product_id": pid,
            "name": row.get("productName") or "?",
            "set_name": row.get("setName") or "?",
            "price": row.get("marketPrice"),
            "rarity": rarity,
            "listings": int(row.get("totalListings") or 0),
            "rank": len(out) + 1,
            "url": PRODUCT_URL + pid,
        })
    return out


def sheet_curl(url, payload):
    """NO `-X POST`. Apps Script answers a POST with a 302 to googleusercontent,
    and `-X` forces curl to re-POST to that redirect, which answers 405 and then
    a Drive "Page Not Found" page. Plain `-d` lets curl follow it as a GET and
    collect the real answer. Cost an hour on 2026-09-15.
    """
    return ["curl", "-s", "-L", "--max-time", "60", url,
            "-H", "Content-Type: application/json", "-d", payload]


def push(cards, url=None, secret=None, runner=None):
    """Send the cards to the Apps Script web app. IT owns the de-duplication.

    Returns {"added": [...], "updated": n}. With no SHEET_URL configured it
    reports every card as added and writes nothing — that is not an error, it
    is how a local dry run behaves.
    """
    url = url or os.environ.get("SHEET_URL")
    secret = secret or os.environ.get("SHEET_SECRET", "")
    if not url:
        print("(no SHEET_URL - dry run, nothing written to the sheet)")
        return {"added": cards, "updated": 0}
    payload = json.dumps({"secret": secret, "cards": cards})
    runner = runner or (lambda p: subprocess.run(
        sheet_curl(url, p), capture_output=True, text=True).stdout)
    raw = runner(payload)
    try:
        answer = json.loads(raw)
    except ValueError:
        raise ScrapeBroke(f"sheet did not answer with JSON: {str(raw)[:200]!r}")
    if answer.get("error"):
        raise ScrapeBroke(f"sheet refused: {answer['error']}")
    return answer


def message(added, updated=0):
    """Only the new cards are news. Nothing new means no message at all."""
    if not added:
        return ""
    lines = [f"New on TCGplayer's most-sold list ({len(added)}):"]
    for c in sorted(added, key=lambda c: -(c.get("price") or 0)):
        price = c.get("price")
        money = f"${price:.2f}" if isinstance(price, (int, float)) else "?"
        lines.append(f"#{c['rank']} {c['name']} ({c['set_name']}) {money}\n{c['url']}")
    lines.append(f"({updated} already-known rows refreshed)")
    return "\n".join(lines)


def main():
    try:
        cards = rank(fetch(min_price=MIN_PRICE)) + rank(fetch())
    except ScrapeBroke as e:
        # A scrape that dies quietly is worse than no scrape. Say so.
        reprice.telegram(f"TCGplayer popular watch BROKE: {e}")
        print(f"ScrapeBroke: {e}", file=sys.stderr)
        return 1

    seen, unique = set(), []
    for c in cards:
        if c["product_id"] not in seen:
            seen.add(c["product_id"])
            unique.append(c)

    try:
        answer = push(unique)
    except ScrapeBroke as e:
        reprice.telegram(f"TCGplayer popular watch: sheet write failed: {e}")
        print(f"ScrapeBroke: {e}", file=sys.stderr)
        return 1
    added = answer.get("added", [])
    print(f"{len(unique)} cards seen, {len(added)} new, "
          f"{answer.get('updated', 0)} refreshed")
    text = message(added, answer.get("updated", 0))
    if text:
        reprice.telegram(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
