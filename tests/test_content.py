"""Content correctness (2 tests)."""
from algebrapath.question_bank import QUESTION_PARAMS, evaluate_sides


def test_every_stored_answer_solves_its_equation_exactly(onto):
    params = {p["id"]: p for p in QUESTION_PARAMS}
    for qid, q in onto.questions.items():
        left, right = evaluate_sides(params[qid], q.answer)
        assert left == right, f"{qid}: {q.equation} with x = {q.answer_text}"


def test_no_distractor_equals_a_correct_answer(onto):
    total = 0
    for qid, ds in onto.distractors.items():
        values = [v for v, _, _ in ds]
        assert onto.questions[qid].answer not in values
        assert len(values) == len(set(values))
        total += len(values)
    assert total == 70
