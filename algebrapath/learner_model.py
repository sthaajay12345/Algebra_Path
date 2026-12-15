"""Bayesian Knowledge Tracing at topic and skill level, plus persistence.

Learner data is deliberately kept OUT of the ontology (privacy): it lives in
small JSON files under data/learners/, keyed by nickname only.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

P_L0 = 0.20   # prior probability of mastery
P_T = 0.15    # probability of learning at each opportunity
P_G = 0.20    # guess
P_S = 0.10    # slip
MASTERED = 0.95
UNLOCK = 0.85
HINTS_AS_WEAK_EVIDENCE = 2  # correct after >= 2 hints counts as incorrect for mastery

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "learners"
NICKNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{2,15}$")


def bkt_update(p_l: float, correct: bool, s: float = P_S, g: float = P_G, t: float = P_T) -> float:
    if correct:
        post = p_l * (1 - s) / (p_l * (1 - s) + (1 - p_l) * g)
    else:
        post = p_l * s / (p_l * s + (1 - p_l) * (1 - g))
    return post + (1 - post) * t


def valid_nickname(nick: str) -> bool:
    """Nickname only: 3-16 letters/digits/_/-, starting with a letter. Spaces (which
    suggest a full real name), e-mail addresses and markup are rejected."""
    return bool(nick) and bool(NICKNAME_RE.match(nick))


@dataclass
class LearnerModel:
    nickname: str
    topic_mastery: dict = field(default_factory=dict)
    skill_mastery: dict = field(default_factory=dict)
    answered: list = field(default_factory=list)          # question ids, in order
    history: list = field(default_factory=list)           # one dict per answer
    misconception_counts: dict = field(default_factory=dict)
    topic_last_practised: dict = field(default_factory=dict)
    question_count: int = 0
    streak: int = 0
    best_streak: int = 0
    badges: list = field(default_factory=list)

    # --------------------------------------------------------------- BKT
    def p_topic(self, topic: str) -> float:
        return self.topic_mastery.get(topic, P_L0)

    def p_skill(self, skill: str) -> float:
        return self.skill_mastery.get(skill, P_L0)

    def is_mastered(self, topic: str) -> bool:
        return self.p_topic(topic) >= MASTERED

    def record(self, question, correct: bool, hints_used: int,
               misconception: Optional[str] = None, value: str = "") -> dict:
        evidence = correct and hints_used < HINTS_AS_WEAK_EVIDENCE
        before = self.p_topic(question.topic)
        was_mastered = self.is_mastered(question.topic)
        self.topic_mastery[question.topic] = bkt_update(before, evidence)
        for s in question.skills:
            self.skill_mastery[s] = bkt_update(self.p_skill(s), evidence)
        self.question_count += 1
        self.answered.append(question.id)
        self.topic_last_practised[question.topic] = self.question_count
        if misconception:
            self.misconception_counts[misconception] = self.misconception_counts.get(misconception, 0) + 1
        self.streak = self.streak + 1 if correct else 0
        self.best_streak = max(self.best_streak, self.streak)
        event = dict(n=self.question_count, question=question.id, topic=question.topic,
                     correct=correct, hints=hints_used, misconception=misconception,
                     value=value, before=round(before, 3),
                     after=round(self.topic_mastery[question.topic], 3))
        self.history.append(event)
        new_badges = self._award_badges(question.topic, correct, was_mastered)
        event["new_badges"] = new_badges
        return event

    # ---------------------------------------------------------- gamification
    def _award(self, badge: str, new: list):
        if badge not in self.badges:
            self.badges.append(badge)
            new.append(badge)

    def _award_badges(self, topic: str, correct: bool, was_mastered: bool) -> list:
        new: list = []
        if correct and self.question_count >= 1:
            self._award("First steps: your first correct answer", new)
        if self.streak >= 5:
            self._award("On a roll: 5 correct in a row", new)
        if not was_mastered and self.is_mastered(topic):
            self._award(f"Mastered: {topic}", new)
        if correct and len(self.history) >= 2:
            prev = [h for h in self.history[:-1] if h["topic"] == topic]
            if prev and prev[-1]["misconception"]:
                self._award("Bounce back: fixed a mistake straight after making it", new)
        return new

    # ----------------------------------------------------------- persistence
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "LearnerModel":
        return cls(**d)


class LearnerStore:
    def __init__(self, directory: Optional[Path | str] = None):
        self.dir = Path(directory) if directory else DATA_DIR
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, nick: str) -> Path:
        if not valid_nickname(nick):
            raise ValueError("invalid nickname")
        return self.dir / f"{nick.lower()}.json"

    def load(self, nick: str) -> LearnerModel:
        p = self._path(nick)
        if p.exists():
            return LearnerModel.from_dict(json.loads(p.read_text(encoding="utf-8")))
        return LearnerModel(nickname=nick)

    def save(self, learner: LearnerModel):
        self._path(learner.nickname).write_text(json.dumps(learner.to_dict(), indent=1),
                                               encoding="utf-8")

    def delete(self, nick: str):
        p = self._path(nick)
        if p.exists():
            p.unlink()
