"""LLM guardrail (5 tests). The LLM is mocked; no network is used."""
from fractions import Fraction

from algebrapath.llm_hints import is_safe_hint, llm_hint


def _q(onto):
    return onto.questions["Q13"], onto.topics["TwoStep"]   # 3x + 5 = 20, x = 5


def test_blocks_final_x_equals(onto):
    q, _ = _q(onto)
    assert not is_safe_hint("Subtract 5 and divide, so x = 5. Does that make sense?", q.answer, q.equation)


def test_blocks_answer_phrase(onto):
    q, _ = _q(onto)
    assert not is_safe_hint("The answer is five, can you see why?", q.answer, q.equation)
    q2 = onto.questions["Q11"]  # 4x = 18, x = 9/2
    assert not is_safe_hint("Would 9/2 work if you checked it?", q2.answer, q2.equation)


def test_allows_safe_socratic_hint(onto):
    q, t = _q(onto)
    safe = "What could you do to both sides to remove the + 5?"
    assert is_safe_hint(safe, q.answer, q.equation)
    text, source = llm_hint(q, t, "fallback", client=lambda prompt: safe)
    assert (text, source) == (safe, "llm")


def test_unsafe_reply_falls_back_to_ontology_hint(onto):
    q, t = _q(onto)
    text, source = llm_hint(q, t, "ONTOLOGY HINT", client=lambda p: "x = 5")
    assert (text, source) == ("ONTOLOGY HINT", "ontology")


def test_network_failure_falls_back(onto):
    q, t = _q(onto)
    def broken(prompt):
        raise ConnectionError("offline")
    assert llm_hint(q, t, "ONTOLOGY HINT", client=broken) == ("ONTOLOGY HINT", "ontology")
