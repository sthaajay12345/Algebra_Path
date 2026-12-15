"""Pedagogical model: pathway, difficulty matching, interleaved review,
misconception diagnosis, remediation and plain-English explanations."""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Optional

from .learner_model import MASTERED, UNLOCK, LearnerModel
from .ontology_service import OntologyService, QuestionInfo
from .question_bank import fmt

REVIEW_EVERY = 6          # every sixth question is an interleaved review
DIFF_TARGET = {"Easy": 1, "Medium": 2, "Hard": 3}


def target_difficulty(p: float) -> str:
    if p < 0.40:
        return "Easy"
    if p < 0.75:
        return "Medium"
    return "Hard"


@dataclass
class Selection:
    question: QuestionInfo
    topic: str
    reason: str
    mode: str  # "learn", "review" or "complete"
    target: str = ""


@dataclass
class Feedback:
    correct: bool
    answer_text: str
    misconception: Optional[str] = None
    misconception_label: str = ""
    feedback: str = ""
    working: str = ""
    worked_example: str = ""
    repeated: bool = False
    mastery_before: float = 0.0
    mastery_after: float = 0.0
    new_badges: list = field(default_factory=list)
    newly_unlocked: list = field(default_factory=list)


class Tutor:
    def __init__(self, onto: OntologyService):
        self.onto = onto
        self.sequence = onto.topic_sequence()

    # ------------------------------------------------------------- pathway
    def is_unlocked(self, learner: LearnerModel, topic: str) -> bool:
        return all(learner.p_topic(p) >= UNLOCK for p in self.onto.topics[topic].prerequisites)

    def topic_states(self, learner: LearnerModel) -> list[dict]:
        out = []
        for t in self.sequence:
            info = self.onto.topics[t]
            state = ("mastered" if learner.is_mastered(t)
                     else "unlocked" if self.is_unlocked(learner, t) else "locked")
            out.append(dict(id=t, label=info.label, state=state, p=learner.p_topic(t),
                            prerequisites=info.prerequisites))
        return out

    def current_topic(self, learner: LearnerModel) -> Optional[str]:
        for t in self.sequence:
            if self.is_unlocked(learner, t) and not learner.is_mastered(t):
                return t
        return None

    def is_complete(self, learner: LearnerModel) -> bool:
        return all(learner.is_mastered(t) for t in self.sequence)

    # ---------------------------------------------------------- selection
    def _pick(self, learner: LearnerModel, topic: str, target: str) -> QuestionInfo:
        qs = self.onto.questions_for(topic)
        answered = set(learner.answered)
        fresh = [q for q in qs if q.id not in answered]
        pool = fresh or qs
        last_seen = {qid: i for i, qid in enumerate(learner.answered)}
        return min(pool, key=lambda q: (abs(q.difficulty_rank - DIFF_TARGET[target]),
                                        last_seen.get(q.id, -1), int(q.id[1:])))

    def next_question(self, learner: LearnerModel) -> Selection:
        mastered = [t for t in self.sequence if learner.is_mastered(t)]
        current = self.current_topic(learner)

        # Interleaved review: every sixth question, revisit the mastered topic
        # practised least recently.
        if mastered and current and (learner.question_count + 1) % REVIEW_EVERY == 0:
            topic = min(mastered, key=lambda t: learner.topic_last_practised.get(t, 0))
            q = self._pick(learner, topic, "Hard")
            reason = (f"Quick review. You mastered “{self.onto.topics[topic].label}” earlier, and "
                      f"it is the topic you practised least recently. Coming back to it now and "
                      f"then helps you remember it.")
            return Selection(q, topic, reason, "review", "Hard")

        if current is None:  # everything mastered: keep practising the hardest questions
            topic = min(self.sequence, key=lambda t: learner.topic_last_practised.get(t, 0))
            q = self._pick(learner, topic, "Hard")
            return Selection(q, topic, "You have mastered every topic. This is extra practice "
                                       "on the topic you have not seen for the longest.",
                             "complete", "Hard")

        p = learner.p_topic(current)
        target = target_difficulty(p)
        q = self._pick(learner, current, target)
        return Selection(q, current, self.explain(learner, current, p, target, q), "learn", target)

    def explain(self, learner, topic, p, target, q) -> str:
        info = self.onto.topics[topic]
        parts = []
        if info.prerequisites:
            pre = ", ".join(f"“{self.onto.topics[x].label}” ({learner.p_topic(x):.0%})"
                            for x in info.prerequisites)
            parts.append(f"This topic opened because you are secure on {pre}.")
        else:
            parts.append("This is a starting topic, so it has no prerequisites.")
        parts.append(f"I estimate your mastery of “{info.label}” at {p:.0%}, "
                     f"so I aimed for a{'n' if target == 'Easy' else ''} {target.lower()} question.")
        if q.difficulty != target:
            parts.append(f"You have already seen the {target.lower()} ones, so this "
                         f"{q.difficulty.lower()} question is the closest match.")
        if p < MASTERED:
            parts.append(f"When your estimate reaches {MASTERED:.0%}, the topic counts as mastered.")
        return " ".join(parts)

    # ------------------------------------------------------------ marking
    def mark(self, learner: LearnerModel, question_id: str, value: Fraction,
             hints_used: int) -> Feedback:
        q = self.onto.questions[question_id]
        correct = value == q.answer
        before_unlocked = {t for t in self.sequence if self.is_unlocked(learner, t)}
        fb = Feedback(correct=correct, answer_text=q.answer_text,
                      mastery_before=learner.p_topic(q.topic))
        mid = None
        if not correct:
            hit = self.onto.diagnose(question_id, value)
            if hit:
                mid, working = hit
                m = self.onto.misconceptions[mid]
                fb.misconception, fb.misconception_label = mid, m.label
                fb.feedback, fb.working = m.feedback, working
        event = learner.record(q, correct, hints_used, mid, fmt(value))
        fb.mastery_after = learner.p_topic(q.topic)
        fb.new_badges = event["new_badges"]
        if mid and learner.misconception_counts.get(mid, 0) >= 2:
            fb.repeated = True
            fb.worked_example = self.onto.topics[q.topic].worked_example
        fb.newly_unlocked = [t for t in self.sequence
                             if self.is_unlocked(learner, t) and t not in before_unlocked]
        if self.is_complete(learner) and "Path complete: every topic mastered" not in learner.badges:
            learner.badges.append("Path complete: every topic mastered")
            fb.new_badges.append("Path complete: every topic mastered")
        return fb
