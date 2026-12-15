"""Pathway and explanation (5 tests)."""
from algebrapath.learner_model import LearnerModel


def test_entry_topic_first(tutor):
    sel = tutor.next_question(LearnerModel("Newbie"))
    assert sel.topic == "OneStepAddSub"
    assert sel.question.difficulty == "Easy"


def test_locked_topics_withheld(tutor):
    L = LearnerModel("Newbie")
    seen = set()
    for _ in range(12):  # answer everything wrongly: should never leave entry topics
        sel = tutor.next_question(L)
        seen.add(sel.topic)
        tutor.mark(L, sel.question.id, sel.question.answer + 1000, 0)
    assert seen <= {"OneStepAddSub", "OneStepMulDiv"}
    assert not tutor.is_unlocked(L, "TwoStep")


def test_difficulty_rises_with_mastery(tutor):
    L = LearnerModel("Climber")
    diffs = []
    for _ in range(3):
        sel = tutor.next_question(L)
        diffs.append(sel.question.difficulty_rank)
        tutor.mark(L, sel.question.id, sel.question.answer, 0)
    assert diffs == sorted(diffs) and diffs[0] < diffs[-1]


def test_explanation_text(tutor):
    L = LearnerModel("Reader")
    L.topic_mastery.update(OneStepAddSub=0.97, OneStepMulDiv=0.96)
    sel = tutor.next_question(L)
    assert sel.topic == "TwoStep"
    assert "secure on" in sel.reason and "%" in sel.reason


def test_completion(tutor):
    L = LearnerModel("Finisher")
    for _ in range(60):
        if tutor.is_complete(L):
            break
        sel = tutor.next_question(L)
        tutor.mark(L, sel.question.id, sel.question.answer, 0)
    assert tutor.is_complete(L)
    assert "Path complete: every topic mastered" in L.badges
