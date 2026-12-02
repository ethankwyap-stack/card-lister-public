"""Synthetic regression cases; no private data or network."""
def test_qty_regressions():
    import listen


    def words(s):
        """Fake a Whisper word list: one word per second, in order."""
        return [{"word": w, "start": float(i), "end": i + 0.9}
                for i, w in enumerate(s.split())]


    def check(said, want):
        got = [(u["name"], u["number"], u.get("qty", 1))
               for u in listen.utterances(words(said))]
        assert got == want, f"\n  said: {said}\n  got:  {got}\n  want: {want}"
        print("ok:", said)


    # "same three" means three TOTAL, not three more.
    check("examplemon $121 out of $202 same three",
          [("examplemon", "121", 3)])

    # a bare "same" is one more copy.
    check("examplemon $121 out of $202 same",
          [("examplemon", "121", 2)])

    # stacked bare "same"s keep adding.
    check("examplemon $121 out of $202 same same",
          [("examplemon", "121", 3)])

    # the filler must not glue itself onto the next card's name.
    check("examplemon $121 out of $202 same three inkling $86 out of $202",
          [("examplemon", "121", 3), ("inkling", "86", 1)])

    # digits work as well as words.
    check("inkling $86 out of $202 same 2", [("inkling", "86", 2)])

    # no duplicates said -> unchanged behaviour.
    check("inkling $86 out of $202", [("inkling", "86", 1)])

    print("\nP3e PASS")


    # P3f: he says the count AFTER the phrase - "109 out of 198. 3." = 3 copies.
    check("atinling $109 out of $198 3 ampharos $49 out of $198",
          [("atinling", "109", 3), ("ampharos", "49", 1)])

    # a big trailing number is not a copy count - nobody owns 198 copies.
    check("atinling $109 out of $198 198 ampharos $49 out of $198",
          [("atinling", "109", 1), ("ampharos", "49", 1)])

    # medium.en writes a spoken number as digits joined by hyphens: "1 -1 -1" = 111.
    check("agron $1 -1 -1 out of $1 -9 -8", [("agron", "111", 1)])
    check("aeron $1 -0 -9 out of $1 -9 -8 3", [("aeron", "109", 3)])


    # P3h: he says "same N" in the MIDDLE of the phrase, before the numbers:
    # "Boltling, same, 2. 92 out of 168." = Boltling 92/168, two copies.
    # Before this, the "2" was read as the card NUMBER and became a Weepinbell.
    check("boltling same 2 92 out of 168", [("boltling", "92", 2)])

    # a mid-phrase "same" with no number after it stays an ordinary word.
    check("boltling same 92 out of 168", [("boltling same", "92", 1)])

    print("\nP3h PASS")
