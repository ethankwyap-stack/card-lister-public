#!/usr/bin/env python3
"""Name the cards -> results.json.

the user says each card out loud as he holds it up: "Skorupi, 121 out of 202".
So the spoken phrase is what counts a card, not the video frames. Counting
frames gave 41 cards for a stack of 18, because one card seen twice looks like
two cards, and two cards seen at once look like one.

Then, per card:
  1. the spoken NUMBER cuts 20,000 reference cards down to a few dozen
  2. the spoken NAME picks the right one out of those - and it can be badly
     misheard ("Pucciana" for Poochyena) and still land, because it is only
     competing against cards numbered 86
  3. the fingerprint of the artwork settles which printing, if the name and
     number still leave more than one

Unannounced frames are reported for refilming. ocr_names() and vision.py are
experimental helpers; main() does not call them.
"""
import difflib, json, pathlib, re, sys
from PIL import Image, ImageOps
from build_ref import artwork, dhash
import listen, vision

HERE = pathlib.Path(__file__).parent
FRAMES = HERE / "frames"
REF = HERE / "ref.json"
OUT = HERE / "results.json"
TRANSCRIPT = HERE / "transcript.json"
TIMES = HERE / "frames" / "times.json"

PAD = 1.5           # seconds either side: he talks while lifting and lowering
NAME_FIT = 0.78     # how close a heard name must be to a real card name
PICK_DIST = 82      # fingerprint agreement needed when the name is ambiguous


def snap(raw, pool, cutoff):
    """Nearest real card name in pool, or ('', 0).

    Lowercase both sides. difflib is case-sensitive, and Whisper writes what it
    hears in lowercase, so "sablai" scored badly against "Sableye" and the card
    was named Escavalier instead.
    """
    low = {n.lower(): n for n in pool}
    m = difflib.get_close_matches(raw.lower(), low, n=1, cutoff=cutoff)
    if not m:
        return "", 0.0
    return low[m[0]], difflib.SequenceMatcher(None, raw.lower(), m[0]).ratio()


def by_voice(u, ref):
    """One spoken card -> the matching reference rows, best first.

    The number is the strong half. Among only the cards numbered 121, a cutoff
    of 0.5 on the name is safe; against all 20,000 names it would be reckless.
    """
    pool = [r for r in ref if r["number"] == u["number"]]
    # "121 out of 202": the 202 names the set. Number + total is nearly unique,
    # so this alone fixes cards whose name Whisper destroys ("Pucciana").
    exact = [r for r in pool if u["total"] and r.get("total") == u["total"]]
    if exact:
        pool = exact
    if not pool:
        return [], ""
    name, _ = snap(u["name"], {r["name"] for r in pool}, 0.5)
    if not name:
        # Nothing numbered 121 is called anything like "pidgey" - so the NUMBER
        # is what Whisper got wrong, not the name ("179 out of 111" is not even
        # possible). Fall back to the name across every card, strictly matched,
        # and let the artwork pick the printing.
        by_name = [r for r in ref if r["name"].lower() == u["name"].lower()]
        if not by_name:
            n2, _ = snap(u["name"], {r["name"] for r in ref}, NAME_FIT)
            by_name = [r for r in ref if r["name"] == n2] if n2 else []
        if by_name:
            return by_name, by_name[0]["name"]
        return pool, ""
    return [r for r in pool if r["name"] == name], name


def wrong_total(u, r):
    """A spoken set total disagrees with the chosen reference card."""
    return bool(u["total"]) and r.get("total") != u["total"]


# --- picture fallback, for cards he did not say ------------------------------
NAME_BOXES = [(0.10, 0.010, 0.80, 0.075), (0.05, 0.005, 0.85, 0.090)]
WORD = re.compile(r"[A-Za-z][A-Za-z'\-é. ]{2,}")


def ocr_names(im):
    import pytesseract
    out, (w, h) = set(), im.size
    for box in NAME_BOXES:
        c = im.crop((int(w * box[0]), int(h * box[1]),
                     int(w * box[2]), int(h * box[3])))
        c = ImageOps.autocontrast(c.convert("L"))
        base = c.resize((c.width * 3, c.height * 3), Image.LANCZOS)
        for img in (base, ImageOps.invert(base)):
            for m in WORD.findall(pytesseract.image_to_string(img, config="--psm 7")):
                out.add(m.strip())
                out.update(x for x in m.split() if len(x) > 3)
    return out


def main():
    if not REF.exists():
        sys.exit("No ref.json - run build_ref.py first")
    ref = json.loads(REF.read_text())
    names = {r["name"] for r in ref}
    times = json.loads(TIMES.read_text()) if TIMES.exists() else {}
    if not TIMES.exists():   # {} is fine: no photos, the voice still counts
        sys.exit(f"No {TIMES} - run scan.py first")
    if not TRANSCRIPT.exists():
        sys.exit("No transcript.json - run listen.py <video> first")
    # A transcript older than the frames is the PREVIOUS video's. Matching
    # against it is silent: it produces a small, plausible, wrong card list.
    if TRANSCRIPT.stat().st_mtime < TIMES.stat().st_mtime:
        sys.exit(f"transcript.json is older than {TIMES.name} - it is the "
                 "previous video's. Run listen.py <video> first.")

    heard_cards = listen.utterances(json.loads(TRANSCRIPT.read_text()))
    print(f"heard {len(heard_cards)} cards")

    # Frames that overlap no spoken card at all: he held something up without
    # saying it. Those are the only ones worth spending picture reads on.
    # Each frame belongs to the ONE card he was announcing closest to it. An
    # overlap window instead let a frame land in two cards at once, which is
    # why the thumbnails came out shifted by one against their labels.
    owner = {}
    for f, t in times.items():
        mid = (t["from"] + t["to"]) / 2
        j, gap = min(((j, max(u["start"] - mid, mid - u["end"], 0))
                      for j, u in enumerate(heard_cards)), key=lambda x: x[1])
        if gap <= PAD:
            owner.setdefault(j, []).append(f)
    spare = set(times) - {f for fs in owner.values() for f in fs}

    out = []
    for i, u in enumerate(heard_cards, 1):
        mine = sorted(owner.get(i - 1, []))
        pool, name = by_voice(u, ref)

        if not pool:
            out.append({"card": i, "frames": mine, "name": None, "set": None,
                        "number": u["number"], "heard": u["name"],
                        "qty": u.get("qty", 1),
                        "variant": u.get("variant", "normal"),
                        "heard_number": u["number"], "heard_total": u["total"],
                        "options": [], "source": "ear", "distance": None,
                        "unsure": True})
            print(f"card {i:2d}: heard {u['name']!r} #{u['number']} - "
                  f"no such number in ref.json  ?? UNSURE")
            continue

        if len(pool) == 1:
            best, dist, unsure = pool[0], 0, False
        else:
            hs = [dhash(artwork(Image.open(FRAMES / f))) for f in mine] or [0]
            dist, best = min(((min(bin(h ^ r["hash"]).count("1") for h in hs), r)
                              for r in pool), key=lambda t: t[0])
            # No name match means the pool is every card with that number, and
            # the fingerprint is picking blind. That is exactly how "Sableye"
            # came back as "Escavalier", stated with confidence.
            unsure = dist > PICK_DIST or not name
        unsure = unsure or wrong_total(u, best)
        qty = u.get("qty", 1)
        out.append({"card": i, "frames": mine, "name": best["name"],
                    "set": best["set"], "number": best["number"],
                    "heard": u["name"], "qty": qty, "source": "ear",
                    "variant": u.get("variant", "normal"),
                    "heard_number": u["number"], "heard_total": u["total"],
                    # The shortlist the fingerprint had to choose between. Shown
                    # on the review page so a flagged card is a click, not a hunt.
                    "options": [{"name": r["name"], "set": r["set"],
                                 "number": r["number"]} for r in pool[:12]]
                               if unsure else [],
                    "distance": dist, "unsure": unsure})
        flag = "  ?? UNSURE" if unsure else ""
        # He says "same" for a duplicate, so one entry can be several cards.
        many = f" x{qty}" if qty > 1 else ""
        foil = "" if u.get("variant", "normal") == "normal" else f" [{u['variant']}]"
        print(f"card {i:2d} ({len(mine)} views): {best['name']} "
              f"({best['set']} {best['number']}){foil}{many}{flag}")

    OUT.write_text(json.dumps(out, indent=1))
    quiet = len(spare)
    total = sum(r.get("qty", 1) for r in out)
    extra = f" ({total} counting duplicates)" if total != len(out) else ""
    print(f"\n{len(out)} cards{extra}, "
          f"{sum(r['unsure'] for r in out)} unsure -> {OUT}")
    if quiet:
        print(f"{quiet} frames had no spoken card - refilm those, or say them")


if __name__ == "__main__":
    main()
