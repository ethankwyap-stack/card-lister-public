# Public-copy verification

The regression suite uses invented records and temporary files. It does not depend on an inventory database or video in this repository.

| Shared code | Checks |
| --- | --- |
| `listen.py`, `identify.py` | Spoken quantities, finishes, reference matching, stale transcript refusal |
| `price.py`, `review.py`, `reprice.py` | Pricing, conditions, quantity ledger, corrections, page JavaScript syntax |
| `export.py`, `tcgids.py` | CSV contents, selected/listed state, synthetic seller IDs |
| `vision.py` | Optional environment key |
| `popular.py`, `sheet/Code.gs`, `orderbot/Code.gs` | Synthetic API and mailbox parsing, ranking, sheet deduplication |

Run `python3 -m pytest -q` and `node --test sheet/Code.test.js orderbot/Code.test.js`.

Known traps: import-time assertions are not counted as pytest tests. Legacy assertion scripts now have collected test functions. Stale-transcript checks must create their own files. Flag corrections must mock pricing instead of silently skipping a network failure.

Not exercised: real video scanning, model downloads/transcription, live pricing/reference APIs, browser interactions, store CSV acceptance, deployed Apps Script, and optional workflow credentials.
