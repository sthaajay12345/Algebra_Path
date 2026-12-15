"""Question parameters, equation rendering, exact solver and the bug library.

This module is used at *build time* by build_ontology.py to generate the
questions and their diagnostic distractors, and at run time only for
parsing learners' answers. All teaching content the tutor shows is read
from the OWL ontology, not from this file.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Callable, Optional

F = Fraction

# ---------------------------------------------------------------------------
# Question parameters: 6 questions per topic, 2 easy, 2 medium, 2 hard.
#   form "add":     x + b = c          form "sub":  x - b = c
#   form "mul":     a x = c            form "div":  x / a = c
#   form "two":     a x + b = c        (b may be negative: a x - |b| = c)
#   form "br":      a (x + b) = c      (b may be negative)
#   form "both":    a x + b = c x + d
# ---------------------------------------------------------------------------
TOPIC_ORDER = ["OneStepAddSub", "OneStepMulDiv", "TwoStep", "Brackets", "BothSides"]

QUESTION_PARAMS = [
    # Topic 1: one-step, addition and subtraction
    dict(id="Q1", topic="OneStepAddSub", diff="Easy", form="add", b=4, c=9),
    dict(id="Q2", topic="OneStepAddSub", diff="Easy", form="add", b=7, c=15),
    dict(id="Q3", topic="OneStepAddSub", diff="Medium", form="sub", b=6, c=11),
    dict(id="Q4", topic="OneStepAddSub", diff="Medium", form="add", b=12, c=30),
    dict(id="Q5", topic="OneStepAddSub", diff="Hard", form="add", b=9, c=4),
    dict(id="Q6", topic="OneStepAddSub", diff="Hard", form="sub", b=8, c=-3),
    # Topic 2: one-step, multiplication and division
    dict(id="Q7", topic="OneStepMulDiv", diff="Easy", form="mul", a=4, c=20),
    dict(id="Q8", topic="OneStepMulDiv", diff="Easy", form="div", a=3, c=6),
    dict(id="Q9", topic="OneStepMulDiv", diff="Medium", form="mul", a=6, c=42),
    dict(id="Q10", topic="OneStepMulDiv", diff="Medium", form="div", a=5, c=4),
    dict(id="Q11", topic="OneStepMulDiv", diff="Hard", form="mul", a=4, c=18),
    dict(id="Q12", topic="OneStepMulDiv", diff="Hard", form="mul", a=6, c=15),
    # Topic 3: two-step equations
    dict(id="Q13", topic="TwoStep", diff="Easy", form="two", a=3, b=5, c=20),
    dict(id="Q14", topic="TwoStep", diff="Easy", form="two", a=2, b=3, c=11),
    dict(id="Q15", topic="TwoStep", diff="Medium", form="two", a=5, b=4, c=29),
    dict(id="Q16", topic="TwoStep", diff="Medium", form="two", a=4, b=7, c=31),
    dict(id="Q17", topic="TwoStep", diff="Hard", form="two", a=3, b=-7, c=8),
    dict(id="Q18", topic="TwoStep", diff="Hard", form="two", a=5, b=12, c=2),
    # Topic 4: equations with brackets
    dict(id="Q19", topic="Brackets", diff="Easy", form="br", a=2, b=3, c=14),
    dict(id="Q20", topic="Brackets", diff="Easy", form="br", a=3, b=2, c=21),
    dict(id="Q21", topic="Brackets", diff="Medium", form="br", a=4, b=-1, c=20),
    dict(id="Q22", topic="Brackets", diff="Medium", form="br", a=5, b=3, c=40),
    dict(id="Q23", topic="Brackets", diff="Hard", form="br", a=3, b=-4, c=6),
    dict(id="Q24", topic="Brackets", diff="Hard", form="br", a=2, b=5, c=4),
    # Topic 5: unknown on both sides
    dict(id="Q25", topic="BothSides", diff="Easy", form="both", a=3, b=2, c=1, d=10),
    dict(id="Q26", topic="BothSides", diff="Easy", form="both", a=5, b=1, c=2, d=13),
    dict(id="Q27", topic="BothSides", diff="Medium", form="both", a=4, b=3, c=1, d=18),
    dict(id="Q28", topic="BothSides", diff="Medium", form="both", a=6, b=5, c=2, d=25),
    dict(id="Q29", topic="BothSides", diff="Hard", form="both", a=7, b=-4, c=3, d=8),
    dict(id="Q30", topic="BothSides", diff="Hard", form="both", a=5, b=9, c=2, d=-3),
]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _signed(n: int) -> str:
    """Render '+ 5' or '− 5' for a constant that follows a term."""
    return f"+ {n}" if n >= 0 else f"− {abs(n)}"


def _coef(a: int) -> str:
    if a == 1:
        return "x"
    if a == -1:
        return "−x"
    return f"{a}x" if a > 0 else f"−{abs(a)}x"


def _num(n: int) -> str:
    return str(n) if n >= 0 else f"−{abs(n)}"


def render(p: dict) -> str:
    f = p["form"]
    if f == "add":
        return f"x + {p['b']} = {_num(p['c'])}"
    if f == "sub":
        return f"x − {p['b']} = {_num(p['c'])}"
    if f == "mul":
        return f"{_coef(p['a'])} = {_num(p['c'])}"
    if f == "div":
        return f"x/{p['a']} = {_num(p['c'])}"
    if f == "two":
        return f"{_coef(p['a'])} {_signed(p['b'])} = {_num(p['c'])}"
    if f == "br":
        return f"{_num(p['a'])}(x {_signed(p['b'])}) = {_num(p['c'])}"
    if f == "both":
        return f"{_coef(p['a'])} {_signed(p['b'])} = {_coef(p['c'])} {_signed(p['d'])}"
    raise ValueError(f)


def evaluate_sides(p: dict, x: Fraction) -> tuple[Fraction, Fraction]:
    """Left- and right-hand side values for a given x (used to check answers)."""
    a, b, c, d = (F(p.get(k, 0)) for k in "abcd")
    f = p["form"]
    if f == "add":
        return x + b, c
    if f == "sub":
        return x - b, c
    if f == "mul":
        return a * x, c
    if f == "div":
        return x / a, c
    if f == "two":
        return a * x + b, c
    if f == "br":
        return a * (x + b), c
    if f == "both":
        return a * x + b, c * x + d
    raise ValueError(f)


def solve(p: dict) -> Fraction:
    a, b, c, d = (F(p.get(k, 0)) for k in "abcd")
    f = p["form"]
    if f == "add":
        return c - b
    if f == "sub":
        return c + b
    if f == "mul":
        return c / a
    if f == "div":
        return c * a
    if f == "two":
        return (c - b) / a
    if f == "br":
        return c / a - b
    if f == "both":
        return (d - b) / (a - c)
    raise ValueError(f)


# ---------------------------------------------------------------------------
# Skills each question exercises
# ---------------------------------------------------------------------------
def involves_negatives(p: dict) -> bool:
    if any(p.get(k, 0) < 0 for k in "abcd"):
        return True
    if p["form"] == "sub":
        return True
    return solve(p) < 0


def required_skills(p: dict) -> list[str]:
    f = p["form"]
    skills = ["Skill_InverseOperations"]
    if f in ("mul", "two", "br", "both"):
        skills.append("Skill_DivideByCoefficient")
    if f == "br":
        skills.insert(0, "Skill_ExpandBrackets")
    if f == "both":
        skills.insert(0, "Skill_CollectLikeTerms")
    if involves_negatives(p):
        skills.append("Skill_HandleNegatives")
    return skills


# ---------------------------------------------------------------------------
# Bug library: each misconception is a buggy rule that predicts a wrong answer.
# A rule returns None when it does not apply to that form of equation.
# ---------------------------------------------------------------------------
def _div(n: Fraction, m: Fraction) -> Optional[Fraction]:
    return None if m == 0 else n / m


def bug_sign_change_omitted(p):
    """Moves a term across '=' without changing its sign."""
    a, b, c, d = (F(p.get(k, 0)) for k in "abcd")
    f = p["form"]
    if f == "add":
        return c + b, f"x = {fmt(c)} + {fmt(b)}"
    if f == "sub":
        return c - b, f"x = {fmt(c)} − {fmt(b)}"
    if f == "two":
        return _div(c + b, a), f"{fmt(a)}x = {fmt(c)} + {fmt(b)}"
    if f == "br":
        return _div(c + a * b, a), f"{fmt(a)}x = {fmt(c)} + {fmt(a * b)}"
    if f == "both":
        return _div(d + b, a - c), f"{fmt(a - c)}x = {fmt(d)} + {fmt(b)}"
    return None


def bug_collected_with_wrong_sign(p):
    """Moves the x-term to the other side without changing its sign."""
    if p["form"] != "both":
        return None
    a, b, c, d = (F(p[k]) for k in "abcd")
    return _div(d - b, a + c), f"{fmt(a + c)}x = {fmt(d - b)}"


def bug_subtracted_coefficient(p):
    """Subtracts the coefficient instead of dividing by it."""
    a, b, c = (F(p.get(k, 0)) for k in "abc")
    f = p["form"]
    if f == "mul":
        return c - a, f"x = {fmt(c)} − {fmt(a)}"
    if f == "two":
        return (c - b) - a, f"{fmt(a)}x = {fmt(c - b)}, then {fmt(c - b)} − {fmt(a)}"
    return None


def bug_divided_wrong_way(p):
    """Divides the coefficient by the constant instead of the other way round."""
    a, b, c = (F(p.get(k, 0)) for k in "abc")
    f = p["form"]
    if f == "mul":
        return _div(a, c), f"x = {fmt(a)} ÷ {fmt(c)}"
    if f == "two":
        return _div(a, c - b), f"{fmt(a)}x = {fmt(c - b)}, then {fmt(a)} ÷ {fmt(c - b)}"
    return None


def bug_partial_bracket_expansion(p):
    """Multiplies only the first term inside the bracket."""
    if p["form"] != "br":
        return None
    a, b, c = (F(p[k]) for k in "abc")
    return _div(c - b, a), f"{fmt(a)}x {_signed(int(b))} = {fmt(c)}"


def bug_wrong_inverse_operation(p):
    """Uses the same operation instead of its inverse (divides instead of multiplying)."""
    if p["form"] != "div":
        return None
    a, c = F(p["a"]), F(p["c"])
    return c / a, f"x = {fmt(c)} ÷ {fmt(a)}"


def bug_equals_as_answer(p):
    """Treats '=' as 'the answer comes next' and gives the right-hand number."""
    if p["form"] not in ("add", "sub", "mul", "div"):
        return None
    c = F(p["c"])
    return c, f"x = {fmt(c)} (the number after '=')"


@dataclass
class MisconceptionDef:
    id: str
    label: str
    kind: str  # "Procedural" or "Conceptual"
    rule: Callable
    affects: list
    common_in: list
    feedback: str
    description: str


MISCONCEPTIONS = [
    MisconceptionDef(
        "SignChangeOmitted", "Moved a term without changing its sign", "Procedural",
        bug_sign_change_omitted, ["Skill_HandleNegatives", "Skill_InverseOperations"],
        ["OneStepAddSub", "TwoStep", "Brackets", "BothSides"],
        "It looks like a number moved to the other side of the equals sign but kept its sign. "
        "Remember the balance: if you take 5 away from one side, you must take 5 away from the "
        "other side too. '+ 5' on the left becomes '− 5' on the right.",
        "Learner transposes a term across '=' without applying the inverse operation.",
    ),
    MisconceptionDef(
        "CollectedWithWrongSign", "Collected x-terms with the wrong sign", "Procedural",
        bug_collected_with_wrong_sign, ["Skill_HandleNegatives", "Skill_CollectLikeTerms"],
        ["BothSides"],
        "When you move an x-term to the other side, its sign changes too. To get rid of '2x' on "
        "the right, subtract 2x from both sides, so the x-terms are taken away, not added.",
        "Learner adds the x-coefficients instead of subtracting when collecting x on one side.",
    ),
    MisconceptionDef(
        "SubtractedCoefficient", "Subtracted the coefficient instead of dividing", "Procedural",
        bug_subtracted_coefficient, ["Skill_DivideByCoefficient"], ["OneStepMulDiv", "TwoStep"],
        "'3x' means 3 multiplied by x. To undo a multiplication you divide, so divide both sides "
        "by 3 rather than taking 3 away.",
        "Learner treats the coefficient as an added term and subtracts it.",
    ),
    MisconceptionDef(
        "DividedWrongWayRound", "Divided the wrong way round", "Procedural",
        bug_divided_wrong_way, ["Skill_DivideByCoefficient"], ["OneStepMulDiv", "TwoStep"],
        "You divided the coefficient by the number, but it is the other way round. If 3x = 15, "
        "then x = 15 ÷ 3. The number goes on top, the coefficient underneath.",
        "Learner computes coefficient ÷ constant instead of constant ÷ coefficient.",
    ),
    MisconceptionDef(
        "PartialBracketExpansion", "Multiplied only the first term in the bracket", "Procedural",
        bug_partial_bracket_expansion, ["Skill_ExpandBrackets"], ["Brackets"],
        "The number outside the bracket multiplies everything inside it. 2(x + 3) is 2x + 6, not "
        "2x + 3. Try drawing arrows from the 2 to each term inside.",
        "Learner multiplies the first term inside the bracket but not the second.",
    ),
    MisconceptionDef(
        "WrongInverseOperation", "Used the same operation instead of its inverse", "Procedural",
        bug_wrong_inverse_operation, ["Skill_InverseOperations"], ["OneStepMulDiv"],
        "x/3 means x divided by 3. To undo a division you multiply, so multiply both sides by 3.",
        "Learner applies the operation shown rather than its inverse.",
    ),
    MisconceptionDef(
        "EqualsAsAnswerSign", "Treated '=' as 'the answer comes next'", "Conceptual",
        bug_equals_as_answer, ["Skill_InverseOperations"], ["OneStepAddSub", "OneStepMulDiv"],
        "The equals sign means both sides balance, not 'here comes the answer'. The number on the "
        "right is what the whole left side is worth. Ask: what value of x makes both sides equal?",
        "Learner reads '=' as an operator announcing a result instead of a statement of balance.",
    ),
]


def fmt(v) -> str:
    """Canonical string for an exact value: '5', '-3', '25/3'."""
    v = F(v)
    return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"


@dataclass
class DistractorDef:
    id: str
    question: str
    value: Fraction
    misconception: str
    working: str


@dataclass
class BuildResult:
    distractors: list = field(default_factory=list)
    collisions: list = field(default_factory=list)


def build_distractors() -> BuildResult:
    """Apply every bug rule to every question; drop answers equal to the correct
    one; on a collision (two bugs, same value) keep the first match and record it."""
    out = BuildResult()
    n = 0
    for p in QUESTION_PARAMS:
        correct = solve(p)
        seen: dict[Fraction, str] = {}
        for m in MISCONCEPTIONS:
            res = m.rule(p)
            if res is None:
                continue
            value, working = res
            if value is None or value == correct:
                continue
            if value in seen:
                out.collisions.append((p["id"], fmt(value), seen[value], m.id))
                continue
            seen[value] = m.id
            n += 1
            out.distractors.append(DistractorDef(f"D{n}_{p['id']}", p["id"], value, m.id, working))
    return out


# ---------------------------------------------------------------------------
# Answer parsing (run time)
# ---------------------------------------------------------------------------
_ANSWER_RE = re.compile(r"^\s*(?:x\s*=\s*)?([+-]?\s*\d+(?:\.\d+)?(?:\s*/\s*[+-]?\d+)?)\s*$", re.I)


def parse_answer(text: str) -> Optional[Fraction]:
    """Accepts '4', 'x = 4', '−3', '7/2', '3.5'. Returns None if not a number."""
    if text is None:
        return None
    t = str(text).replace("−", "-").replace("–", "-").strip()
    if len(t) > 30:
        return None
    m = _ANSWER_RE.match(t)
    if not m:
        return None
    body = m.group(1).replace(" ", "")
    try:
        if "/" in body:
            num, den = body.split("/")
            if F(den) == 0:
                return None
            return F(num) / F(den)
        return F(body)
    except (ValueError, ZeroDivisionError):
        return None


def parse_fraction(s: str) -> Fraction:
    """Parse a canonical stored value such as '25/3' or '-2'."""
    return F(s)
