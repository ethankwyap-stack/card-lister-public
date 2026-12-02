# Card Lister

**Turn a narrated Pokémon card video into a listing file (CSV) you upload to your store.**

![Python](https://img.shields.io/badge/Python-3-blue)
![OpenCV](https://img.shields.io/badge/OpenCV-card_crops-green)
![Whisper](https://img.shields.io/badge/Whisper-local_transcription-blue)
![Tesseract](https://img.shields.io/badge/Tesseract-experimental_OCR-grey)
![Cost](https://img.shields.io/badge/cost-%240-green)

This is a public copy of a private tool, with fresh history and no card data.
Test inputs are made up. Bring your own video and build the reference catalogue locally.
The main workflow runs locally with free tools and needs no API key or hosting.
Pricing and reference downloads need internet access. Optional cloud integrations need your own accounts.

## Why I built it

Listing hundreds of cards by hand was slow. I wanted to film a stack, say each card's name and number, and review the listing details in one place.

## How it works

1. **Scan** — `scan.py` crops and straightens cards with OpenCV, groups similar frames, and keeps the sharpest image.
2. **Listen** — `listen.py` runs Whisper locally and parses spoken names, numbers, finishes, and duplicate counts.
3. **Identify** — `identify.py` matches speech to the reference catalogue and uses artwork fingerprints to resolve printings; uncertain matches are flagged. `vision.py` is an optional experimental Gemini helper, outside the main pipeline.
4. **Price** — `price.py` looks up market prices through the Pokémon TCG API, applies condition multipliers, and saves quantities in SQLite.
5. **Review** — `review.py` opens a local page to correct flagged cards, change conditions and quantities, and select cards to list.
6. **Export** — `export.py` writes TCGplayer and eBay CSV files and marks the selected cards as listed locally.

```mermaid
flowchart LR
    scan[Scan video] --> listen[Listen to narration]
    listen --> identify[Identify cards]
    identify --> price[Price]
    price --> review[Review]
    review --> export[Export CSV]
```

The spoken phrases count the cards. Frames provide photos and artwork matches.
Unannounced frames are reported for refilming. Tesseract OCR and Gemini helpers exist in the code, but `identify.py` does not call them in its main flow.

## What I found

The private workflow lists hundreds of cards in under 2 hours.
That result comes from using the private tool; this public copy contains no benchmark video or inventory to reproduce it.

## Tech

| Tool | Role |
| --- | --- |
| Python | Pipeline, pricing, exports, and local HTTP server |
| OpenCV, NumPy, Pillow | Card detection, perspective correction, sharpness, and artwork fingerprints |
| FFmpeg | Video sampling and audio extraction |
| faster-whisper | Local Whisper transcription on CPU |
| Tesseract, pytesseract | Experimental OCR helper |
| SQLite | Inventory, per-video quantities, and review state |
| curl | Reference and price API requests |
| Google Apps Script, JavaScript | Optional popular-card sheet and order-email notifications |
| pytest, Node test runner | Synthetic regression tests |

## Run it

Use Python 3.11 or newer with a compatible faster-whisper installation. Install FFmpeg, curl, and Tesseract with your system package manager. Node is needed for the JavaScript tests.

From the repository directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Build `ref.json` from the public Pokémon TCG API. The script accepts a page count; its default downloads only part of the catalogue. Choose enough pages for the sets you plan to scan. Check the output for skipped pages before continuing.

```sh
python3 build_ref.py 100
```

Put your own video in `video/`. Hold each card clearly and say its name and collector number as “name, number out of set total.” Say the finish before the name. Then run:

```sh
./run.sh video/sample.mov
python3 review.py
```

Whisper downloads its model on first use. API outages can interrupt reference downloads or pricing. Review uncertain identities and prices before exporting.

In the local review page, select cards to list. Then:

```sh
python3 export.py
```

The files appear in `exports/`. Upload the appropriate listing file (CSV) to your store. The tool does not upload listings itself. Export marks rows as listed locally; that status does not confirm a store accepted the file.

TCGplayer IDs are filled from your own Seller Portal pricing exports in `tcg_exports/`. Without matching exports, those IDs remain blank. Check each marketplace's current import requirements before uploading.

`.env.example` documents optional environment variables. Export them in your shell; the scripts do not load that file automatically. Gemini requires an API account and may cost money outside provider quotas. Leave `GEMINI_KEY` unset for the free local workflow. The popular-card sheet setup is in [sheet/SETUP.md](sheet/SETUP.md); order notifications are documented in `orderbot/Code.gs`. The optional sheet workflow runs manually and requires your own repository secrets.

## Tests

Run in the activated environment:

```sh
python3 -m pytest -q
node --test sheet/Code.test.js orderbot/Code.test.js
```

Tests use synthetic inline records and temporary files, with mocked pricing for flag corrections. No private database, video, transcript, mailbox, or network is needed. Deleted private-data tests: none; `test_stale.py` was rebuilt with temporary scan files. These tests do not prove video recognition quality, live APIs, store imports, or deployed Apps Script behavior.

## How I built it

I designed the workflow and made the product calls, and wrote the code with Claude Code as my pair programmer.

[LinkedIn](https://www.linkedin.com/in/ethan-yap-827a45346/)
