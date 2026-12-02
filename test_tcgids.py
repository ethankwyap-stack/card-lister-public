"""P12 — fill the blank TCGplayer Id column from his own TCGplayer export."""
import csv, os, sqlite3, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export, price, tcgids

# Invented rows in the TCGplayer pricing-export format.
SAMPLE = [
    {"TCGplayer Id": "900001", "Product Line": "Pokemon", "Set Name": "Example Set B",
     "Product Name": "Fuzzling", "Number": "104/156", "Condition": "Near Mint"},
    {"TCGplayer Id": "900002", "Product Line": "Pokemon", "Set Name": "Example Set C",
     "Product Name": "Munchling", "Number": "173/236", "Condition": "Near Mint"},
    {"TCGplayer Id": "900003", "Product Line": "Pokemon", "Set Name": "Example Set C",
     "Product Name": "Munchling", "Number": "173/236", "Condition": "Lightly Played"},
]


def write_export(folder):
    path = os.path.join(folder, "tcg-export.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=export.TCG_COLUMNS)
        w.writeheader()
        for r in SAMPLE:
            w.writerow({c: r.get(c, "") for c in export.TCG_COLUMNS})
    return path


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        write_export(self.d)
        self.ids = tcgids.load(self.d)

    def test_p12_number_matches_despite_the_set_size_suffix(self):
        # cards.db stores "104"; TCGplayer writes "104/156". Same card.
        self.assertEqual(
            tcgids.find(self.ids, "Example Set B", "Fuzzling", "104", "Near Mint"),
            "900001")

    def test_p12a_condition_picks_the_right_sku(self):
        self.assertEqual(
            tcgids.find(self.ids, "Example Set C", "Munchling", "173", "Lightly Played"),
            "900003")

    def test_p12b_a_card_he_has_no_export_for_returns_nothing(self):
        self.assertIsNone(
            tcgids.find(self.ids, "Example Set D", "Handling", "91", "Near Mint"))

    def test_p12c_matching_ignores_case_and_stray_spaces(self):
        self.assertEqual(
            tcgids.find(self.ids, " example set b ", "FUZZLING", "104", "near mint"),
            "900001")

    def test_p12d_export_fills_the_id_when_a_match_exists(self):
        db = os.path.join(self.d, "t.db")
        con = sqlite3.connect(db)
        con.executescript(price.SCHEMA)
        for name, sett, num in [("Fuzzling", "Example Set B", "104"),
                                ("Handling", "Example Set D", "91")]:
            con.execute(
                "INSERT INTO cards(card_key,name,set_name,number,variant,qty,"
                "condition,market_price,chosen_price,selected,status) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (f"{name.lower()}|x|{num}|normal", name, sett, num, "normal", 1,
                 "Near Mint", 1.0, 1.0, 1, "unlisted"))
        con.commit(); con.close()

        made = export.run(db, os.path.join(self.d, "out"), ids_dir=self.d)
        with open(made["tcgplayer"], newline="") as f:
            rows = {r["Product Name"]: r["TCGplayer Id"] for r in csv.DictReader(f)}
        self.assertEqual(rows["Fuzzling"], "900001")
        self.assertEqual(rows["Handling"], "", "no export for that set -> stays blank")


if __name__ == "__main__":
    unittest.main(verbosity=2)
