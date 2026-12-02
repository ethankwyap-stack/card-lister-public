#!/usr/bin/env python3
"""Video of cards -> one straightened image per card, in frames/.

the user films by flipping through a stack. So for each sampled frame we cut out
the card being held up, then group consecutive cut-outs that look the same and
keep the sharpest one from each group.

ffmpeg's mpdecimate was tried first and is useless here: hand-held camera noise
makes every frame "different", so a 32s clip produced 1942 images.
"""
import json, shutil, subprocess, sys, tempfile, pathlib
import cv2
import numpy as np
from PIL import Image
from build_ref import dhash
from cardcrop import find_card

HERE = pathlib.Path(__file__).parent
OUT = HERE / "frames"

FPS = 3            # frames sampled per second
SAME_DIST = 45     # <= this many of 256 bits differ => still the same card
MIN_FRAMES = 1     # a card seen in a single sample still counts


def sharpness(img):
    """Higher = more in focus, so we keep the crispest view of each card."""
    g = np.asarray(img.convert("L"), dtype=float)
    lap = (-4 * g + np.roll(g, 1, 0) + np.roll(g, -1, 0)
           + np.roll(g, 1, 1) + np.roll(g, -1, 1))
    return float(lap.var())


def main(video):
    video = pathlib.Path(video).expanduser()
    if not video.exists():
        sys.exit(f"No such video: {video}")

    shutil.rmtree(OUT, ignore_errors=True)   # rerun must not pile up duplicates
    OUT.mkdir(parents=True)

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", str(video),
             "-vf", f"fps={FPS}", "-q:v", "2", f"{tmp}/f%05d.jpg"], check=True)
        paths = sorted(pathlib.Path(tmp).glob("f*.jpg"))
        if not paths:
            sys.exit("ffmpeg produced no frames")

        crops = []
        for p in paths:
            card = find_card(cv2.imread(str(p)))
            if card is None:
                continue                      # no card clearly on show
            png = f"{tmp}/{p.stem}_card.png"
            cv2.imwrite(png, card)
            img = Image.open(png)
            # Seconds into the video. listen.py records when each word was
            # spoken, so without this there is nothing to line the two up with.
            secs = (int(p.stem[1:]) - 1) / FPS
            crops.append((png, dhash(img), sharpness(img), secs))

        if not crops:
            # The voice counts cards, not the photos, so carry on with none.
            print("no cards detected - no photos, the voice still counts them")

        groups, cur, prev = [], [], None
        for png, h, sharp, secs in crops:
            if prev is not None and bin(h ^ prev).count("1") > SAME_DIST:
                groups.append(cur)
                cur = []
            cur.append((png, sharp, secs))
            prev = h
        groups.append(cur)

        kept, times = 0, {}
        for g in groups:
            if len(g) < MIN_FRAMES:
                continue
            kept += 1
            best = max(g, key=lambda t: t[1])
            name = f"card_{kept:04d}.png"
            shutil.copy(best[0], OUT / name)
            # from/to, not just the one frame: he says the name while the card
            # is up, which may be a second either side of the sharpest frame.
            times[name] = {"at": best[2], "from": g[0][2], "to": g[-1][2]}
        (OUT / "times.json").write_text(json.dumps(times, indent=1))

    print(f"{len(paths)} samples -> {len(crops)} card crops -> {kept} cards in {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: scan.py <video file>")
    main(sys.argv[1])
