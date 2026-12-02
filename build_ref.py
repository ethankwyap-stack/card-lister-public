#!/usr/bin/env python3
"""Download official card artwork and fingerprint it -> ref.json.

A "fingerprint" (dHash) is 64 bits saying which parts of the picture are
brighter than the part to their left. Two photos of the same card give
almost the same bits, even at different angles and lighting.

Run once. Rerun only when new sets come out.
"""
import io, json, pathlib, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

HERE = pathlib.Path(__file__).parent
REF = HERE / "ref.json"
API = "https://api.pokemontcg.io/v2/cards"
PAGE_SIZE = 250


def curl(url):
    """curl, not urllib: pokemontcg.io 403s urllib's user-agent."""
    for attempt in range(5):
        r = subprocess.run(["curl", "-s", "--max-time", "60", url],
                           capture_output=True)
        if r.stdout:
            return r.stdout
        time.sleep(2 ** attempt)
    return b""


def curl_json(url):
    """Same, but the API also serves plain-text 5xx pages that are not JSON."""
    for attempt in range(5):
        raw = curl(url)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            time.sleep(2 ** attempt)
    return None


def dhash(img, size=16):
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(g.getdata())  # ponytail: fine until Pillow 14
    bits = 0
    for row in range(size):
        for col in range(size):
            left = px[row * (size + 1) + col]
            right = px[row * (size + 1) + col + 1]
            bits = (bits << 1) | (left > right)
    return bits


# The picture window on a modern card. Border, name bar and rules text are
# where glare and crop error live, so we fingerprint the artwork alone.
ART = (0.07, 0.11, 0.93, 0.47)


def artwork(img):
    w, h = img.size
    return img.crop((int(w * ART[0]), int(h * ART[1]),
                     int(w * ART[2]), int(h * ART[3])))


def fingerprint(card):
    raw = curl(card["images"]["small"])
    if not raw:
        return None
    try:
        img = Image.open(io.BytesIO(raw))
    except Exception:
        return None
    # printedTotal is the "/202" the user reads out. Number + printedTotal is very
    # nearly a unique key, which rescues cards whose name Whisper mangles.
    return {"id": card["id"], "name": card["name"], "set": card["set"]["name"],
            "total": str(card["set"].get("printedTotal", "")),
            "number": card["number"], "hash": dhash(artwork(img))}


def main(pages):
    out, missed = [], []
    for page in range(1, pages + 1):
        body = curl_json(f"{API}?page={page}&pageSize={PAGE_SIZE}")
        if not body or "data" not in body:
            # One flaky page must not cost us the other 79.
            missed.append(page)
            print(f"page {page}: API down after retries, skipped")
            continue
        cards = body["data"]
        if not cards:
            print(f"page {page}: empty, end of catalogue")
            break
        with ThreadPoolExecutor(max_workers=12) as pool:
            got = [f for f in pool.map(fingerprint, cards) if f]
        out.extend(got)
        print(f"page {page}: {len(got)}/{len(cards)} fingerprinted (total {len(out)})")

    REF.write_text(json.dumps(out))
    print(f"{len(out)} cards -> {REF} ({REF.stat().st_size // 1024} KB)")
    if missed:
        print(f"MISSED pages {missed} - rerun to fill them in")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
