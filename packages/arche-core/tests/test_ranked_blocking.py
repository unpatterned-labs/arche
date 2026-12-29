"""Word blocking that ranks, does not depend on the batch, and reports the runner-up."""

import pytest
from arche.ids import edge_decision_id
from arche.resolve import dedupe, reconcile
from arche.resolve._block import ranked_token_pairs, token_candidate_pairs

NAME = [{"field": "name", "kind": "name", "weight": 2.0}]


def _named(prefix, names, **extra):
    return [{"id": f"{prefix}{i}", "name": n, **extra} for i, n in enumerate(names)]


def test_a_records_candidates_do_not_depend_on_the_other_records():
    b = _named("b", [f"Karfi Clinic {i}" for i in range(30)] + ["Other Place"] * 5)
    one = _named("a", ["Karfi Post"])
    many = one + _named("x", ["Karfi Store"] * 60)
    alone = {j for i, j in ranked_token_pairs(one, b, ("name",), keep=None) if i == 0}
    crowd = {j for i, j in ranked_token_pairs(many, b, ("name",), keep=None) if i == 0}
    assert alone == crowd == set(range(30))
    # What it replaces: 61 x 30 is over the pair budget, so the word was dropped for everyone.
    assert not [p for p in token_candidate_pairs(many, b, ("name",)) if p[0] == 0]


def test_the_rarest_shared_words_come_first():
    b = _named("b", [f"Health Clinic {i}" for i in range(40)] + ["Gyaranya Health Clinic"])
    a = _named("a", ["Gyaranya Clinic Health"])
    assert list(ranked_token_pairs(a, b, ("name",), keep=1)) == [(0, 40)]


def test_ties_with_the_last_kept_are_kept():
    b = _named("b", ["Nicholas Jackson"] * 7 + ["Nicholas Reed"])
    a = _named("a", ["Nicholas Jackson"])
    assert {j for _, j in ranked_token_pairs(a, b, ("name",), keep=3)} == set(range(7))


def test_an_agreeing_date_is_kept_whatever_its_rank():
    b = _named("b", ["Nicholas Jackson"] * 5, dob="1970-01-01")
    b.append({"id": "right", "name": "Nicholas J Jackson Reed", "dob": "1988-03-02"})
    a = [{"id": "a", "name": "Nicholas Jackson", "dob": "1988-03-02"}]
    without = {j for _, j in ranked_token_pairs(a, b, ("name",), keep=2)}
    kept = {j for _, j in ranked_token_pairs(a, b, ("name",), keep=2, agree_fields=("dob",))}
    assert 5 not in without
    assert 5 in kept


def test_two_common_words_together_still_block():
    b = _named("b", ["nicholas brown"] * 6 + ["mary jackson"] * 6 + ["nicholas jackson"])
    a = _named("a", ["Jackson, Nicholas"])
    pairs = list(ranked_token_pairs(a, b, ("name",), keep=None, token_cap=5))
    assert pairs == [(0, 12)]


def test_a_word_too_common_alone_proposes_nothing():
    b = _named("b", [f"clinic {i}" for i in range(60)])
    assert list(ranked_token_pairs(_named("a", ["clinic x"]), b, ("name",), token_cap=50)) == []


@pytest.mark.parametrize("keep", [0, -1, 2.5, "50"])
def test_block_keep_is_checked(keep):
    with pytest.raises(ValueError, match="block_keep"):
        reconcile(_named("a", ["x"]), _named("b", ["x"]), NAME, block_keep=keep)


def test_dedupe_does_not_depend_on_which_record_was_asked():
    # The first record has many closer neighbours, so it does not keep the last
    # one; the last one does keep it. dedupe reads each pair in one direction.
    names = ["Alpha Beta Gamma"] + [f"Alpha Beta Gamma {w}" for w in ("one", "two", "three")]
    names += ["Gamma Delta Epsilon Zeta"]
    records = _named("r", names)
    kw = {"block_keep": 2, "threshold": 0.9, "review_margin": 0.9}
    forward = {frozenset((m["a_id"], m["b_id"])) for m in dedupe(records, NAME, **kw)["matches"]}
    back = {frozenset((m["a_id"], m["b_id"]))
            for m in dedupe(records[::-1], NAME, **kw)["matches"]}
    assert forward == back
    assert frozenset(("r0", "r4")) in forward


def test_runner_up_is_reported_and_holds_only_when_asked():
    a = _named("a", ["Makera Health Clinic", "Gyaranya Dispensary"])
    b = _named("b", ["Makera Health Clinic", "Makera Health Clinics", "Gyaranya Dispensary"])
    plain = reconcile(a, b, NAME, block=None)
    rows = {r["a_id"]: r for r in plain["runner_up"]}
    assert rows["a0"]["gap"] < 0.3 < rows["a1"]["gap"]
    assert "min_gap" not in plain["pins"]
    assert all("runner_up_gap" not in m for m in plain["matches"])
    held = reconcile(a, b, NAME, block=None, min_gap=0.3)
    by_a = {}
    for m in held["matches"]:
        by_a.setdefault(m["a_id"], set()).add(m["decision"])
        assert m["decision_id"] == edge_decision_id(m, held["pins"])
    assert by_a["a0"] == {"review"}
    assert "match" in by_a["a1"]
    assert held["pins"]["min_gap"] == 0.3


def test_one_candidate_has_no_runner_up():
    out = reconcile(_named("a", ["Karfi Post"]), _named("b", ["Karfi Post"]), NAME, block=None)
    assert out["runner_up"] == [{"a_id": "a0", "best": 1.0, "next": None, "gap": None}]


def test_min_gap_is_checked_and_not_mixed_with_other_names():
    a, b = _named("a", ["x"]), _named("b", ["x"])
    with pytest.raises(ValueError, match="min_gap"):
        reconcile(a, b, NAME, min_gap=1.5)
    with pytest.raises(ValueError, match="names_field"):
        reconcile(a, b, NAME, min_gap=0.1, names_field="names")


def test_the_candidate_rule_is_pinned_only_where_it_can_change_a_decision():
    a, b = _named("a", ["Karfi Post"]), _named("b", ["Karfi Post"])
    assert "candidates" not in reconcile(a, b, NAME)["pins"]
    for kw in ({"unique_match": True}, {"min_gap": 0.1}, {"block_keep": 10}):
        assert reconcile(a, b, NAME, **kw)["pins"]["candidates"]["rule"] == "ranked_words@1"
