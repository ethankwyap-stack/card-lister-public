"""P8 / P9 — export.py writes both CSVs and marks the rows listed. No network."""
import csv, os, sqlite3, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export, price


def seed(db, rows):
    con = sqlite3.connect(db)
    con.executescript(price.SCHEMA)
    for name, qty, sel in rows:
        con.execute(
            "INSERT INTO cards(card_key,name,set_name,number,variant,qty,"
            "condition,market_price,chosen_price,tcg_url,selected,status) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"{name.lower()}|swsh|1|normal", name, "Example Set A", "1",
             "normal", qty, "Near Mint", 1.00, 1.00, "http://x", sel, "unlisted"))
    con.commit()
    con.close()


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.db = os.path.join(self.d, "t.db")
        self.out = os.path.join(self.d, "exports")

    def read(self, path):
        with open(path, newline="") as f:
            return list(csv.DictReader(f))

    def test_p8_three_selected_three_rows(self):
        seed(self.db, [("Fuzzling", 1, 1), ("Sparkling", 1, 1), ("Napling", 1, 1),
                       ("Copyling", 1, 0)])
        made = export.run(self.db, self.out)
        tcg = self.read(made["tcgplayer"])
        eb = self.read(made["ebay"])
        self.assertEqual(len(tcg), 3, f"tcgplayer rows: {len(tcg)}")
        self.assertEqual(len(eb), 3, f"ebay rows: {len(eb)}")
        self.assertEqual(list(tcg[0].keys()), export.TCG_COLUMNS)

    def test_p9_rows_marked_listed(self):
        seed(self.db, [("Fuzzling", 1, 1), ("Sparkling", 1, 1), ("Napling", 1, 1),
                       ("Copyling", 1, 0)])
        export.run(self.db, self.out)
        con = sqlite3.connect(self.db)
        listed = con.execute(
            "SELECT name FROM cards WHERE status='listed' ORDER BY name").fetchall()
        untouched = con.execute(
            "SELECT status FROM cards WHERE name='Copyling'").fetchone()[0]
        con.close()
        self.assertEqual([r[0] for r in listed], ["Fuzzling", "Napling", "Sparkling"])
        self.assertEqual(untouched, "unlisted")

    def test_p9a_second_export_is_empty(self):
        seed(self.db, [("Fuzzling", 1, 1)])
        export.run(self.db, self.out)
        made = export.run(self.db, self.out)
        self.assertEqual(made, {}, "already-listed cards must not export twice")

    def test_p8a_qty_expands_on_ebay_only(self):
        seed(self.db, [("Fuzzling", 3, 1)])
        made = export.run(self.db, self.out)
        self.assertEqual(len(self.read(made["ebay"])), 3, "one eBay line per copy")
        tcg = self.read(made["tcgplayer"])
        self.assertEqual(len(tcg), 1, "TCGplayer uses a quantity column, not copies")
        self.assertEqual(tcg[0]["Add to Quantity"], "3")


if __name__ == "__main__":
    unittest.main(verbosity=2)
