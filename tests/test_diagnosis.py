"""Diagnosis (1 test, 5 cases)."""
from fractions import Fraction as F


def test_diagnosis_cases(onto, tutor):
    from algebrapath.learner_model import LearnerModel
    L = LearnerModel("Tester")
    cases = [
        ("Q13", F(5), True, None),                          # correct
        ("Q13", F(25, 3), False, "SignChangeOmitted"),      # sign error
        ("Q13", F(12), False, "SubtractedCoefficient"),     # coefficient
        ("Q19", F(11, 2), False, "PartialBracketExpansion"),  # bracket
        ("Q13", F(99), False, None),                        # unknown: not mislabelled
    ]
    for qid, value, correct, misc in cases:
        fb = tutor.mark(L, qid, value, 0)
        assert fb.correct is correct, (qid, value)
        assert fb.misconception == misc, (qid, value)
