"""Answer parsing (11 tests)."""
from fractions import Fraction

import pytest

from algebrapath.question_bank import parse_answer


@pytest.mark.parametrize("text,expected", [
    ("4", Fraction(4)),
    ("x = 4", Fraction(4)),
    ("−3", Fraction(-3)),
    ("-3", Fraction(-3)),
    ("7/2", Fraction(7, 2)),
    ("3.5", Fraction(7, 2)),
])
def test_accepts(text, expected):
    assert parse_answer(text) == expected


@pytest.mark.parametrize("text", ["abc", "1/0", "2x", "", "x ="])
def test_rejects(text):
    assert parse_answer(text) is None
