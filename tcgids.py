"""Fill the blank `TCGplayer Id` column from the user's own TCGplayer exports.

pokemontcg.io has no TCGplayer product ids, so `export.py` writes that column
blank and TCGplayer's importer cannot match the row. The fix is his own data:
download a pricing export per set from the TCGplayer Seller Portal, drop the
CSVs in `tcg_exports/`, and this reads the ids straight out of them.

Stdlib only.
"""
import csv
import pathlib

HERE = pathlib.Path(__file__).parent
EXPORTS_IN = HERE / "tcg_exports"


def clean(text):
    return (text or "").strip().lower()


def bare_number(text):
    """cards.db stores "104"; TCGplayer writes "104/156". Same card."""
    return clean(text).split("/")[0].lstrip("0") or "0"


def key(set_name, name, number, condition):
    return (clean(set_name), clean(name), bare_number(number), clean(condition))


def load(folder=EXPORTS_IN):
    """Read every CSV in the folder into {key: TCGplayer Id}."""
    folder = pathlib.Path(folder)
    ids = {}
    if not folder.is_dir():
        return ids
    for path in sorted(folder.glob("*.csv")):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                pid = (row.get("TCGplayer Id") or "").strip()
                if not pid:
                    continue
                ids[key(row.get("Set Name"), row.get("Product Name"),
                        row.get("Number"), row.get("Condition"))] = pid
    return ids


def find(ids, set_name, name, number, condition):
    """The id, or None. None is normal — he has not exported every set."""
    return ids.get(key(set_name, name, number, condition))
