"""P10a-c — the weekly reprice. No network: lookup is injected."""
import os, sqlite3, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import price, reprice


def seed(db, rows):
    con = sqlite3.connect(db)
    con.executescript(price.SCHEMA)
    for name, cond, market, status in rows:
        con.execute(
            "INSERT INTO cards(card_key,name,set_name,number,variant,qty,"
            "condition,market_price,chosen_price,selected,status) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (f"{name.lower()}|swsh|1|normal", name, "Example Set A", "1",
             "normal", 1, cond, market, price.chosen(market, cond), 1, status))
    con.commit()
    con.close()


def fake(prices):
    def _lookup(card):
        return {"market_price": prices[card["name"]]}
    return _lookup


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.db = os.path.join(self.d, "t.db")

    def get(self, name):
        con = sqlite3.connect(self.db)
        r = con.execute("SELECT market_price,chosen_price,condition FROM cards "
                        "WHERE name=?", (name,)).fetchone()
        con.close()
        return r

    def test_p10a_only_listed_rows_move(self):
        seed(self.db, [("Fuzzling", "Near Mint", 1.00, "listed"),
                       ("Copyling", "Near Mint", 1.00, "unlisted")])
        reprice.run(self.db, lookup=fake({"Fuzzling": 2.00, "Copyling": 9.99}))
        self.assertEqual(self.get("Fuzzling")[0], 2.00)
        self.assertEqual(self.get("Copyling")[0], 1.00, "unlisted must not be touched")

    def test_p10b_condition_is_kept_and_reapplied(self):
        seed(self.db, [("Fuzzling", "Lightly Played", 1.00, "listed")])
        reprice.run(self.db, lookup=fake({"Fuzzling": 2.00}))
        market, mine, cond = self.get("Fuzzling")
        self.assertEqual(cond, "Lightly Played")
        self.assertAlmostEqual(mine, 1.70, places=2)   # 2.00 * 0.85

    def test_p10c_message_lists_only_real_moves(self):
        seed(self.db, [("Fuzzling", "Near Mint", 1.00, "listed"),
                       ("Napling", "Near Mint", 5.00, "listed")])
        moves = reprice.run(self.db, lookup=fake({"Fuzzling": 2.00, "Napling": 5.00}))
        self.assertEqual([m["name"] for m in moves], ["Fuzzling"])
        text = reprice.message(moves)
        self.assertIn("Fuzzling", text)
        self.assertNotIn("Napling", text)

    def test_p10d_no_moves_means_no_message(self):
        seed(self.db, [("Fuzzling", "Near Mint", 1.00, "listed")])
        self.assertEqual(reprice.run(self.db, lookup=fake({"Fuzzling": 1.00})), [])

    def test_p10e_a_dead_api_does_not_wipe_a_price(self):
        seed(self.db, [("Fuzzling", "Near Mint", 1.00, "listed")])
        def dead(card):
            raise price.ApiDown("boom")
        reprice.run(self.db, lookup=dead)
        self.assertEqual(self.get("Fuzzling")[0], 1.00, "a failure must not zero a price")


if __name__ == "__main__":
    unittest.main(verbosity=2)
