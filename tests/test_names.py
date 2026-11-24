from ipc_dlt.names import ascii_fold, case_clashes, is_symbol, same_ignoring_case


def test_ascii_pddl_symbols():
    for name in ("a", "truck1", "at-robby", "on_table", "L1", "x-_9"):
        assert is_symbol(name), name


def test_non_symbols():
    for name in ("", "1truck", "-a", "_a", "a b", "a.b", "a\n", "?x", "café", "Αlpha"):
        assert not is_symbol(name), name


def test_folding_lowercases_ascii_only():
    assert ascii_fold("At-Robby_L1") == "at-robby_l1"
    # Non-ASCII letters are left alone (str.lower would change them).
    assert ascii_fold("Α") == "Α"
    assert ascii_fold("İ") == "İ"


def test_same_ignoring_case():
    assert same_ignoring_case("Truck", "tRUCK")
    assert not same_ignoring_case("truck", "trucks")
    assert not same_ignoring_case("α", "Α")


def test_case_clashes_groups_names_differing_only_by_case():
    assert case_clashes(["at", "AT", "in", "At", "on", "in"]) == [["at", "AT", "At"]]
    assert case_clashes(["a", "b"]) == []
