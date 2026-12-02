#!/usr/bin/env python3
"""Video -> what the user said, with a timestamp on every word. -> transcript.json

He says each card out loud as he holds it up ("Sneasel, eighty six"). The
timestamps are the whole point: they are what ties a spoken name to the picture
that was on screen at that moment.

Runs on the Mac. No account, no upload, no cost.
"""
import json, pathlib, re, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).parent
OUT = HERE / "transcript.json"
# Which video this transcript came from. price.py needs it so that reprocessing
# one video REPLACES its copies instead of adding them a second time.
SOURCE = HERE / "video.txt"
# Local CPU transcription model.
MODEL = "medium.en"

# Pokemon numbers are spoken, so Whisper writes them as words.
WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
         "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
         "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
         "hundred": 100}

# He says the finish before the name: "reverse holo Skorupi, 121 out of 202".
# Whisper writes "holo" as "hollow" about as often as it gets it right.
# A bare number said AFTER a card's phrase is a copy count ("109 out of 198. 3.").
# Capped so a re-read set total ("198") can never become a copy count.
MAX_QTY = 20

VARIANTS = {"reverse": "reverseHolofoil", "holo": "holofoil",
            "hollow": "holofoil", "foil": "holofoil"}


def clean(word):
    """Whisper hears "121 out of 202" as money and writes "$121 out of $202".
    Strip the currency and punctuation so the digits survive."""
    return word.strip().strip(".,!?").lstrip("$").replace(",", "").lower()


def spoken_number(tokens):
    """['eighty','six'] -> '86'. Returns None if there is no number in there.

    Whisper writes '86' sometimes and 'eighty six' others, so handle both.
    """
    total, seen = 0, False
    for t in tokens:
        t = clean(t)
        if t.isdigit():
            return t
        if t in WORDS:
            v = WORDS[t]
            total = total * 100 if v == 100 else total + v
            seen = True
    return str(total) if seen else None


def join_digits(words):
    """medium.en writes a spoken number as hyphen-joined digits: "1 -1 -1" = 111.

    The leading hyphen is the continuation mark, so glue such a word onto the
    previous one. A plain "3" has no hyphen and stays its own word, which is
    what keeps a trailing copy count from being swallowed by the number.
    """
    out = []
    for w in words:
        raw = w["word"].strip().strip(".,!?").replace(",", "")
        if out and re.fullmatch(r"-\d+", raw) and clean(out[-1]["word"]).isdigit():
            out[-1] = {**out[-1], "word": clean(out[-1]["word"]) + raw[1:],
                       "end": w["end"]}
            continue
        out.append(w)
    return out


def utterances(words):
    """Split the transcript into one entry per card he announced.

    He says "<name>, <number> out of <total>". That phrase IS the card, so it,
    not the video frames, is what we count. Counting frames gave 41 cards for
    18, because one card seen twice looked like two cards.

    He owns duplicates, so he can say "same" instead of reading the same card
    out again. "same three" means three copies TOTAL, not three more; a bare
    "same" is one more copy. Both only count between cards, never mid-phrase,
    so a stray "same" cannot split a card in half.

    A finish word said before the name ("holo", "reverse holo") becomes the
    card's variant and is kept out of the name. Said after the phrase it would
    land on the NEXT card, so it only counts before.
    """
    words = join_digits(words)
    out, buf, dup = [], [], False
    same_here, pend_qty = None, None

    def bump(n=None):
        """Apply a pending 'same' to the last card. n is a TOTAL, not an extra."""
        out[-1]["qty"] = int(n) if n else out[-1]["qty"] + 1

    for w in words:
        txt_w = clean(w["word"])

        # A lone number between cards is a copy count, not a new card.
        if out and not buf and not dup:
            n = spoken_number([txt_w])
            if n and 2 <= int(n) <= MAX_QTY:
                out[-1]["qty"] = int(n)
                out[-1]["end"] = w["end"]
                continue

        # "same" is only a duplicate marker between cards, never inside one.
        if out and not buf and txt_w == "same":
            if dup:
                bump()                    # the previous "same" had no count
            dup = True
            out[-1]["end"] = w["end"]     # so this card owns those frames too
            continue

        # "same N" said INSIDE a phrase - "Beldum, same, 2. 92 out of 168" -
        # is this card's copy count, not part of its number. Without this the
        # "2" became the card number and Beldum turned into a Weepinbell.
        if buf and txt_w == "same":
            same_here = w
            continue
        if same_here:
            n = spoken_number([txt_w])
            if n and 2 <= int(n) <= MAX_QTY:
                pend_qty, same_here = int(n), None
                continue
            buf.append(same_here)         # ordinary word after all
            same_here = None

        if dup:
            n = spoken_number([txt_w])
            dup = False
            if n:
                bump(n)
                out[-1]["end"] = w["end"]
                continue
            bump()                        # no number followed: one more copy

        buf.append(w)
        txt = [clean(x["word"]) for x in buf]
        # ... N out of M  -> the phrase is complete
        if len(txt) >= 4 and txt[-2] == "of" and txt[-3] == "out":
            num, total = spoken_number(txt[:-3][-2:]), spoken_number(txt[-1:])
            head = [x for x in txt[:-4] if not x.isdigit() and x not in WORDS]
            variant = "reverseHolofoil" if "reverse" in head else next(
                (VARIANTS[x] for x in head if x in VARIANTS), "normal")
            name = " ".join(x for x in head if x not in VARIANTS)
            if num:
                out.append({"name": name.strip(), "number": num, "total": total,
                            "qty": pend_qty or 1, "variant": variant,
                            "start": buf[0]["start"], "end": w["end"]})
            buf, pend_qty = [], None

    if dup:
        bump()                            # video ended on a bare "same"
    return out


def transcribe(video):
    from faster_whisper import WhisperModel
    with tempfile.TemporaryDirectory() as tmp:
        wav = f"{tmp}/a.wav"
        # 16 kHz mono is what Whisper wants; anything else it resamples anyway.
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video),
                        "-ac", "1", "-ar", "16000", wav], check=True)
        m = WhisperModel(MODEL, device="cpu", compute_type="int8")
        segs, _ = m.transcribe(wav, word_timestamps=True, language="en")
        return [{"word": w.word.strip(), "start": w.start, "end": w.end}
                for s in segs for w in s.words]


def main(video):
    video = pathlib.Path(video).expanduser()
    if not video.exists():
        sys.exit(f"No such video: {video}")
    words = transcribe(video)
    OUT.write_text(json.dumps(words, indent=1))
    SOURCE.write_text(video.name)
    print(" ".join(w["word"] for w in words))
    print(f"\n{len(words)} words -> {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: listen.py <video file>")
    main(sys.argv[1])
