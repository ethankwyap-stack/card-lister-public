"""Step 5 — write the TCGplayer and eBay CSVs for every ticked card.

Reads cards.db where selected=1 and status='unlisted', writes two CSVs into
exports/, then flips those rows to status='listed' so they never export twice.
Stdlib only.
"""
import csv
import datetime
import pathlib
import sqlite3
import sys

import tcgids

HERE = pathlib.Path(__file__).parent
DB = HERE / "cards.db"
EXPORTS = HERE / "exports"

# The 16 columns TCGplayer generates, in order. Do not rename or reorder them.
# Source: help.tcgplayer.com "Importing and Exporting CSVs to Mass Update
# Prices and Quantities".
TCG_COLUMNS = [
    "TCGplayer Id", "Product Line", "Set Name", "Product Name", "Title",
    "Number", "Rarity", "Condition", "TCG Market Price", "TCG Direct Low",
    "TCG Low Price With Shipping", "TCG Low Price", "Total Quantity",
    "Add to Quantity", "TCG Marketplace Price", "Photo URL",
]

# Minimal eBay File Exchange "add" template.
EBAY_COLUMNS = [
    "Action(SiteID=US|Country=US|Currency=USD|Version=1193)", "CustomLabel",
    "Category", "Title", "Description", "ConditionID", "Quantity", "Format",
    "StartPrice", "Duration", "Location",
]

EBAY_CATEGORY = "183454"          # Pokémon TCG > Individual Cards
EBAY_CONDITION = "4000"           # Used — ungraded singles
VARIANT_LABEL = {"reverseHolofoil": "Reverse Holo", "holofoil": "Holo"}


def pick(db):
    """The ticked, not-yet-listed rows, A-Z."""
    db.row_factory = sqlite3.Row
    return db.execute(
        "SELECT * FROM cards WHERE selected=1 AND status='unlisted' "
        "ORDER BY name COLLATE NOCASE").fetchall()


def tcg_condition(row):
    """TCGplayer writes the finish into the condition cell."""
    finish = VARIANT_LABEL.get(row["variant"])
    return f"{row['condition']} {finish}" if finish else row["condition"]


def title(row):
    """One eBay title, hard-capped at eBay's 80 characters."""
    finish = VARIANT_LABEL.get(row["variant"])
    parts = ["Pokemon", row["name"]]
    if finish:
        parts.append(finish)
    parts += [row["set_name"], row["number"], row["condition"]]
    return " ".join(str(p) for p in parts if p)[:80]


def tcg_row(row, ids=None):
    price = f"{row['chosen_price']:.2f}"
    condition = tcg_condition(row)
    # His own TCGplayer export is the only source of product ids. A miss is
    # normal - he has not exported every set - and leaves the cell blank.
    pid = tcgids.find(ids or {}, row["set_name"], row["name"],
                      row["number"], condition) or ""
    return {
        "TCGplayer Id": pid,
        "Product Line": "Pokemon",
        "Set Name": row["set_name"],
        "Product Name": row["name"],
        "Title": "",
        "Number": row["number"],
        "Rarity": "",
        "Condition": condition,
        "TCG Market Price": f"{row['market_price']:.2f}",
        "TCG Direct Low": "",
        "TCG Low Price With Shipping": "",
        "TCG Low Price": "",
        "Total Quantity": "",     # blank: "Add to Quantity" is the safe column
        "Add to Quantity": str(row["qty"]),
        "TCG Marketplace Price": price,
        "Photo URL": "",
    }


def ebay_row(row, copy_no):
    return {
        EBAY_COLUMNS[0]: "Add",
        "CustomLabel": f"{row['card_key']}#{copy_no}",
        "Category": EBAY_CATEGORY,
        "Title": title(row),
        "Description": title(row),
        "ConditionID": EBAY_CONDITION,
        "Quantity": "1",
        "Format": "FixedPrice",
        "StartPrice": f"{row['chosen_price']:.2f}",
        "Duration": "GTC",
        "Location": "",
    }


def write(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)
    return str(path)


def run(db_path=DB, out_dir=EXPORTS, ids_dir=None):
    """Write both CSVs and mark the rows listed. {} when nothing is ticked."""
    out_dir = pathlib.Path(out_dir)
    ids = tcgids.load(ids_dir if ids_dir is not None else tcgids.EXPORTS_IN)
    db = sqlite3.connect(db_path)
    try:
        rows = pick(db)
        if not rows:
            return {}
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        made = {
            "tcgplayer": write(out_dir / f"tcgplayer-{stamp}.csv", TCG_COLUMNS,
                               [tcg_row(r, ids) for r in rows]),
            "ebay": write(out_dir / f"ebay-{stamp}.csv", EBAY_COLUMNS,
                          [ebay_row(r, n) for r in rows
                           for n in range(1, max(int(r["qty"] or 1), 1) + 1)]),
        }
        db.executemany("UPDATE cards SET status='listed' WHERE card_key=?",
                       [(r["card_key"],) for r in rows])
        db.commit()
        return made
    finally:
        db.close()


def main():
    made = run()
    if not made:
        print("Nothing ticked. Open review.py and tick some cards first.")
        return 1
    for label, path in made.items():
        print(f"{label}: {path}")
    blank = sum(1 for line in open(made["tcgplayer"]).readlines()[1:]
                if line.startswith(","))
    if blank:
        print(f"{blank} row(s) have no TCGplayer Id. Export those sets from the "
              f"Seller Portal into tcg_exports/ and run this again.")
    print("Those cards now read status='listed'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
