"""Learner model (2 tests)."""
from algebrapath.learner_model import P_L0, LearnerModel, bkt_update


def test_bkt_moves_in_the_right_direction():
    assert bkt_update(P_L0, True) > P_L0
    assert bkt_update(0.6, False) < 0.6
    p = P_L0
    for _ in range(3):
        p = bkt_update(p, True)
    assert p > 0.95  # three in a row from 20% (documented as generous in the report)


def test_heavy_hint_use_is_not_counted_as_mastery(onto):
    q = onto.questions["Q1"]
    a, b = LearnerModel("Alpha"), LearnerModel("Bravo")
    for _ in range(4):
        a.record(q, True, hints_used=0)
        b.record(q, True, hints_used=2)
    assert a.p_topic("OneStepAddSub") > 0.95
    assert b.p_topic("OneStepAddSub") < 0.5
