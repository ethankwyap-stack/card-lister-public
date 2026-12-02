"""Prove-lines P12* — daily TCGplayer popular watch.

No network. `fetch` takes its runner injected, exactly like reprice's lookup.
"""
import json
import popular

SAMPLE = {"results": [{"results": [
    {"productId": 111.0, "productName": "Flameling - 006/165", "setName": "Example Set L",
     "marketPrice": 320.5, "rarityName": "Illustration Rare", "sealed": False,
     "totalListings": 900.0},
    {"productId": 222.0, "productName": "Destined Rivals Elite Trainer Box",
     "setName": "SV10", "marketPrice": 140.0, "rarityName": None, "sealed": False,
     "totalListings": 50.0},
    {"productId": 444.0, "productName": "Code Card - Pitch Black",
     "setName": "ME05", "marketPrice": 0.03, "rarityName": "Code Card",
     "sealed": False, "totalListings": 10.0},
    {"productId": 333.0, "productName": "Sparkling", "setName": "Example Set K",
     "marketPrice": 6.24, "rarityName": "Holo Rare", "sealed": False,
     "totalListings": 700.0},
]}]}


def runner_ok(_body):
    return json.dumps(SAMPLE)


def test_p12a_sealed_dropped_and_ranked():
    """P12a: sealed boxes and code cards are dropped, the rest ranked 1..n.

    The Elite Trainer Box in the sample reports `sealed: false`, exactly as the
    live endpoint does. Its EMPTY rarityName is what must catch it.
    """
    cards = popular.rank(popular.fetch(runner=runner_ok))
    assert [c["product_id"] for c in cards] == ["111", "333"], cards
    assert [c["rank"] for c in cards] == [1, 2]
    assert cards[0]["url"] == "https://www.tcgplayer.com/product/111"
    assert cards[0]["price"] == 320.5
    print("P12a ok")


def test_p12b_broken_scrape_is_loud():
    """P12b: an empty body, bad JSON, or zero rows raises. Never a quiet pass."""
    for bad in ["", "Internal Server Error", '{"results":[{"results":[]}]}']:
        try:
            popular.fetch(runner=lambda _b, out=bad: out)
        except popular.ScrapeBroke:
            continue
        raise AssertionError(f"silently accepted {bad!r}")
    print("P12b ok")


def test_p12c_only_new_cards_are_announced():
    """P12c: the message names only what the sheet reported as newly added."""
    added = [{"name": "Flameling - 006/165", "set_name": "Example Set L", "price": 320.5,
              "rank": 1, "url": "https://www.tcgplayer.com/product/111"}]
    text = popular.message(added, updated=12)
    assert "Flameling - 006/165" in text
    assert "Sparkling" not in text
    assert "12" in text
    assert popular.message([], updated=24) == ""
    print("P12c ok")


def test_p12d_min_price_filter_reaches_the_body():
    """P12d: min_price becomes a real marketPrice range filter in the payload."""
    seen = {}

    def spy(body):
        seen.update(json.loads(body))
        return json.dumps(SAMPLE)

    popular.fetch(min_price=5, runner=spy)
    assert seen["filters"]["range"] == {"marketPrice": {"gte": 5}}, seen["filters"]
    assert seen["algorithm"] == "sales_synonym_v2"
    print("P12d ok")


def test_p12l_sheet_curl_never_forces_post():
    """P12l: no `-X POST`. It survives Google's 302 and gets the real answer.

    With `-X POST` curl re-POSTs to googleusercontent, which answers 405 and a
    Drive "Page Not Found" page instead of the JSON.
    """
    cmd = popular.sheet_curl("https://example.com/exec", "{}")
    assert "-X" not in cmd, cmd
    assert "-L" in cmd and "-d" in cmd
    print("P12l ok")


if __name__ == "__main__":
    test_p12a_sealed_dropped_and_ranked()
    test_p12b_broken_scrape_is_loud()
    test_p12c_only_new_cards_are_announced()
    test_p12d_min_price_filter_reaches_the_body()
    test_p12l_sheet_curl_never_forces_post()
    print("all popular prove-lines pass")
