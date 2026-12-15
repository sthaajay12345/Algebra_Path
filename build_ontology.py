"""Generate the AlgebraPath OWL 2 ontology and check it with HermiT.

Writes:
  ontology/algebrapath.owl           asserted ontology (open this in Protégé)
  ontology/algebrapath_inferred.owl  the same ontology plus HermiT's inferences

This script is the reproducible record of every modelling decision. Run:
    python build_ontology.py
Java is needed for the HermiT reasoner (it ships inside Owlready2).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from owlready2 import (
    AllDifferent, AllDisjoint, DataProperty, FunctionalProperty, ObjectProperty,
    Thing, TransitiveProperty, default_world, get_ontology, locstr, sync_reasoner,
)

from algebrapath import question_bank as qb

IRI = "http://example.org/algebrapath.owl#"
HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "ontology"
ASSERTED = OUT_DIR / "algebrapath.owl"
INFERRED = OUT_DIR / "algebrapath_inferred.owl"

# ---------------------------------------------------------------------------
# Curriculum content (knowledge acquisition, Section 4.2 of the report)
# ---------------------------------------------------------------------------
TOPICS = {
    "OneStepAddSub": dict(
        order=1, kind="OneStep", entry=True, prereqs=[],
        label="One-step equations: adding and subtracting",
        concepts=["Variable", "Constant", "LinearEquation"],
        skills=["Skill_InverseOperations", "Skill_HandleNegatives", "Skill_CheckBySubstitution"],
        worked=("Solve x + 7 = 12.\n"
                "Step 1: 7 is added to x, so do the inverse: subtract 7 from both sides.\n"
                "Step 2: x + 7 − 7 = 12 − 7, so x = 5.\n"
                "Check: 5 + 7 = 12 ✓"),
        hints=["What has been done to x? Which operation would undo it?",
               "Whatever you do to one side, do to the other. If a number is added to x, "
               "subtract it from both sides.",
               "Example: for x + 7 = 12, subtract 7 from both sides: x = 12 − 7. "
               "Now do the same with your numbers."],
    ),
    "OneStepMulDiv": dict(
        order=2, kind="OneStep", entry=True, prereqs=[],
        label="One-step equations: multiplying and dividing",
        concepts=["Variable", "Coefficient", "LinearEquation"],
        skills=["Skill_InverseOperations", "Skill_DivideByCoefficient", "Skill_CheckBySubstitution"],
        worked=("Solve 4x = 28.\n"
                "Step 1: 4x means 4 × x. Undo multiplying by dividing.\n"
                "Step 2: divide both sides by 4: x = 28 ÷ 4 = 7.\n"
                "Check: 4 × 7 = 28 ✓\n"
                "For x/3 = 5, undo dividing by multiplying both sides by 3: x = 15."),
        hints=["Is x being multiplied or divided? What is the opposite operation?",
               "If x is multiplied by a number, divide both sides by that number. "
               "If x is divided by a number, multiply both sides by it.",
               "Example: 4x = 28 → x = 28 ÷ 4. x/3 = 5 → x = 5 × 3. "
               "The answer can be a fraction."],
    ),
    "TwoStep": dict(
        order=3, kind="MultiStep", entry=False, prereqs=["OneStepAddSub", "OneStepMulDiv"],
        label="Two-step equations",
        concepts=["Variable", "Coefficient", "Constant", "Term", "LinearEquation"],
        skills=["Skill_InverseOperations", "Skill_DivideByCoefficient", "Skill_HandleNegatives",
                "Skill_CheckBySubstitution"],
        worked=("Solve 3x + 4 = 19.\n"
                "Step 1: remove the constant first: subtract 4 from both sides → 3x = 15.\n"
                "Step 2: divide both sides by 3 → x = 5.\n"
                "Check: 3 × 5 + 4 = 19 ✓"),
        hints=["Which number is furthest from x? Deal with that one first.",
               "First add or subtract to get the x-term on its own, then divide by the "
               "coefficient.",
               "Example: 3x + 4 = 19 → 3x = 19 − 4 = 15 → x = 15 ÷ 3. "
               "Follow the same two steps."],
    ),
    "Brackets": dict(
        order=4, kind="MultiStep", entry=False, prereqs=["TwoStep"],
        label="Equations with brackets",
        concepts=["Variable", "Coefficient", "Constant", "Expression", "LinearEquation"],
        skills=["Skill_ExpandBrackets", "Skill_InverseOperations", "Skill_DivideByCoefficient",
                "Skill_HandleNegatives", "Skill_CheckBySubstitution"],
        worked=("Solve 3(x + 2) = 24.\n"
                "Step 1: expand: 3 × x + 3 × 2 → 3x + 6 = 24.\n"
                "Step 2: subtract 6 from both sides → 3x = 18.\n"
                "Step 3: divide by 3 → x = 6.\n"
                "Check: 3(6 + 2) = 24 ✓"),
        hints=["What does the number in front of the bracket do to each term inside?",
               "Expand the bracket first: multiply every term inside by the number outside. "
               "Then solve the two-step equation.",
               "Example: 3(x + 2) = 24 → 3x + 6 = 24 → 3x = 18 → x = 18 ÷ 3. "
               "Watch the sign of the second term."],
    ),
    "BothSides": dict(
        order=5, kind="MultiStep", entry=False, prereqs=["TwoStep"],
        label="Equations with the unknown on both sides",
        concepts=["Variable", "Coefficient", "Constant", "Term", "LinearEquation"],
        skills=["Skill_CollectLikeTerms", "Skill_InverseOperations", "Skill_DivideByCoefficient",
                "Skill_HandleNegatives", "Skill_CheckBySubstitution"],
        worked=("Solve 5x + 3 = 2x + 18.\n"
                "Step 1: subtract 2x from both sides → 3x + 3 = 18.\n"
                "Step 2: subtract 3 from both sides → 3x = 15.\n"
                "Step 3: divide by 3 → x = 5.\n"
                "Check: 5 × 5 + 3 = 28 and 2 × 5 + 18 = 28 ✓"),
        hints=["Can you get all the x-terms onto one side?",
               "Subtract the smaller x-term from both sides, so x appears only once. "
               "Then you have a two-step equation.",
               "Example: 5x + 3 = 2x + 18 → 3x + 3 = 18 → 3x = 15 → x = 15 ÷ 3."],
    ),
}

SKILLS = {
    "Skill_InverseOperations": ("Use inverse operations", "Undo an operation by applying its inverse to both sides."),
    "Skill_HandleNegatives": ("Handle negative numbers", "Work correctly with negative numbers and subtraction when rearranging."),
    "Skill_ExpandBrackets": ("Expand brackets", "Multiply every term inside a bracket by the factor outside."),
    "Skill_CollectLikeTerms": ("Collect like terms", "Gather x-terms on one side and constants on the other."),
    "Skill_DivideByCoefficient": ("Divide by the coefficient", "Isolate x by dividing both sides by its coefficient."),
    "Skill_CheckBySubstitution": ("Check by substitution", "Verify a solution by substituting it back into the equation."),
}

CONCEPTS = {
    "Variable": ("Variable", "An unknown quantity, written as a letter such as x."),
    "Coefficient": ("Coefficient", "The number that multiplies a variable, e.g. 3 in 3x."),
    "Constant": ("Constant", "A fixed number in an expression, e.g. 5 in 3x + 5."),
    "Term": ("Term", "A single number, variable, or product of them, separated by + or −."),
    "Expression": ("Expression", "A combination of terms without an equals sign, e.g. 2(x + 3)."),
    "LinearEquation": ("Linear equation", "A statement that two expressions of degree one in x are equal."),
}

DIFFICULTIES = {"Easy": 1, "Medium": 2, "Hard": 3}


def build():
    onto = get_ontology(IRI)
    with onto:
        # ------------------------------ TBox --------------------------------
        class MathematicalConcept(Thing): pass
        class Variable(MathematicalConcept): pass
        class Coefficient(MathematicalConcept): pass
        class Constant(MathematicalConcept): pass
        class Term(MathematicalConcept): pass
        class Expression(MathematicalConcept): pass
        class Equation(MathematicalConcept): pass
        class LinearEquation(Equation): pass

        class CurriculumElement(Thing): pass
        class Topic(CurriculumElement): pass
        class OneStepTopic(Topic): pass
        class MultiStepTopic(Topic): pass
        class EntryTopic(Topic): pass
        class Skill(CurriculumElement): pass

        class Question(Thing): pass
        class Distractor(Thing): pass
        class Misconception(Thing): pass
        class ProceduralMisconception(Misconception): pass
        class ConceptualMisconception(Misconception): pass
        class LearningResource(Thing): pass
        class Hint(LearningResource): pass
        class DifficultyLevel(Thing): pass
        class Learner(Thing): pass

        AllDisjoint([MathematicalConcept, CurriculumElement, Question, Distractor,
                     Misconception, LearningResource, DifficultyLevel, Learner])
        AllDisjoint([Variable, Coefficient, Constant, Expression, Equation])
        AllDisjoint([Topic, Skill])
        AllDisjoint([OneStepTopic, MultiStepTopic])
        AllDisjoint([ProceduralMisconception, ConceptualMisconception])

        # ------------------------------ RBox --------------------------------
        class hasPrerequisite(ObjectProperty, TransitiveProperty):
            domain = [Topic]; range = [Topic]
        class isPrerequisiteOf(ObjectProperty, TransitiveProperty):
            domain = [Topic]; range = [Topic]
            inverse_property = hasPrerequisite
        class belongsToTopic(ObjectProperty, FunctionalProperty):
            domain = [Question]; range = [Topic]
        class hasDifficulty(ObjectProperty, FunctionalProperty):
            domain = [Question]; range = [DifficultyLevel]
        class requiresSkill(ObjectProperty):
            domain = [Question]; range = [Skill]
        class hasDistractor(ObjectProperty):
            domain = [Question]; range = [Distractor]
        class indicatesMisconception(ObjectProperty, FunctionalProperty):
            domain = [Distractor]; range = [Misconception]
        class affectsSkill(ObjectProperty):
            domain = [Misconception]; range = [Skill]
        class commonIn(ObjectProperty):
            domain = [Misconception]; range = [Topic]
        class hasHint(ObjectProperty):
            domain = [Topic]; range = [Hint]
        class developsSkill(ObjectProperty):
            domain = [Topic]; range = [Skill]
        class involvesConcept(ObjectProperty):
            domain = [Topic]; range = [MathematicalConcept]

        class equationText(DataProperty, FunctionalProperty):
            domain = [Question]; range = [str]
        class correctAnswer(DataProperty, FunctionalProperty):
            domain = [Question]; range = [str]
        class distractorValue(DataProperty, FunctionalProperty):
            domain = [Distractor]; range = [str]
        class workingShown(DataProperty, FunctionalProperty):
            domain = [Distractor]; range = [str]
        class feedbackText(DataProperty, FunctionalProperty):
            domain = [Misconception]; range = [str]
        class hintText(DataProperty, FunctionalProperty):
            domain = [Hint]; range = [str]
        class hintLevel(DataProperty, FunctionalProperty):
            domain = [Hint]; range = [int]
        class topicOrder(DataProperty, FunctionalProperty):
            domain = [Topic]; range = [int]
        class workedExample(DataProperty, FunctionalProperty):
            domain = [Topic]; range = [str]
        class difficultyRank(DataProperty, FunctionalProperty):
            domain = [DifficultyLevel]; range = [int]
        class description(DataProperty, FunctionalProperty):
            range = [str]

        def lab(ind, text, comment=None):
            ind.label = [locstr(text, lang="en")]
            if comment:
                ind.comment = [locstr(comment, lang="en")]

        # ------------------------------ ABox --------------------------------
        diffs = {}
        for name, rank in DIFFICULTIES.items():
            d = DifficultyLevel(name)
            d.difficultyRank = rank
            lab(d, name)
            diffs[name] = d
        AllDifferent(list(diffs.values()))

        skills = {}
        for sid, (label, desc) in SKILLS.items():
            s = Skill(sid)
            s.description = desc
            lab(s, label)
            skills[sid] = s
        AllDifferent(list(skills.values()))

        concept_cls = dict(Variable=Variable, Coefficient=Coefficient, Constant=Constant,
                           Term=Term, Expression=Expression, LinearEquation=LinearEquation)
        concepts = {}
        for cid, (label, desc) in CONCEPTS.items():
            c = concept_cls[cid](f"Concept_{cid}")
            c.description = desc
            lab(c, label)
            concepts[cid] = c

        topics = {}
        for tid, t in TOPICS.items():
            cls = OneStepTopic if t["kind"] == "OneStep" else MultiStepTopic
            ind = cls(f"Topic_{tid}")
            if t["entry"]:
                ind.is_a.append(EntryTopic)
            ind.topicOrder = t["order"]
            ind.workedExample = t["worked"]
            lab(ind, t["label"])
            ind.developsSkill = [skills[s] for s in t["skills"]]
            ind.involvesConcept = [concepts[c] for c in t["concepts"]]
            for level, text in enumerate(t["hints"], start=1):
                h = Hint(f"Hint_{tid}_{level}")
                h.hintText = text
                h.hintLevel = level
                lab(h, f"{t['label']}: hint {level}")
                ind.hasHint.append(h)
            topics[tid] = ind
        for tid, t in TOPICS.items():
            topics[tid].hasPrerequisite = [topics[p] for p in t["prereqs"]]
        AllDifferent(list(topics.values()))

        miscs = {}
        for m in qb.MISCONCEPTIONS:
            cls = ProceduralMisconception if m.kind == "Procedural" else ConceptualMisconception
            ind = cls(m.id)
            ind.feedbackText = m.feedback
            ind.description = m.description
            lab(ind, m.label)
            ind.affectsSkill = [skills[s] for s in m.affects]
            ind.commonIn = [topics[t] for t in m.common_in]
            miscs[m.id] = ind

        questions = {}
        for p in qb.QUESTION_PARAMS:
            q = Question(p["id"])
            q.equationText = qb.render(p)
            q.correctAnswer = qb.fmt(qb.solve(p))
            q.belongsToTopic = topics[p["topic"]]
            q.hasDifficulty = diffs[p["diff"]]
            q.requiresSkill = [skills[s] for s in qb.required_skills(p)]
            lab(q, f"{p['id']}: {qb.render(p)}")
            questions[p["id"]] = q

        built = qb.build_distractors()
        for d in built.distractors:
            ind = Distractor(d.id)
            ind.distractorValue = qb.fmt(d.value)
            ind.workingShown = d.working
            ind.indicatesMisconception = miscs[d.misconception]
            lab(ind, f"{d.question} wrong answer {qb.fmt(d.value)}")
            questions[d.question].hasDistractor.append(ind)

        # ----------------------- Defined (equivalent) classes ---------------
        class AdvancedTopic(Topic):
            equivalent_to = [Topic & hasPrerequisite.some(Topic & hasPrerequisite.some(Topic))]
        class MultiSkillQuestion(Question):
            equivalent_to = [Question & requiresSkill.min(3, Skill)]
        class ChallengeQuestion(Question):
            equivalent_to = [Question & hasDifficulty.value(diffs["Hard"])]
        class DiagnosticQuestion(Question):
            equivalent_to = [Question & hasDistractor.some(Distractor)]
        class BracketQuestion(Question):
            equivalent_to = [Question & requiresSkill.value(skills["Skill_ExpandBrackets"])]
        class SignRelatedMisconception(Misconception):
            equivalent_to = [Misconception & affectsSkill.value(skills["Skill_HandleNegatives"])]

        # Class annotations for readers in Protégé
        for cls, text in [
            (AdvancedTopic, "Inferred: a topic whose prerequisite itself has a prerequisite."),
            (MultiSkillQuestion, "Inferred: a question that requires at least three distinct skills."),
            (ChallengeQuestion, "Inferred: a question of Hard difficulty."),
            (DiagnosticQuestion, "Inferred: a question with at least one diagnostic distractor."),
            (BracketQuestion, "Inferred: a question that requires expanding brackets."),
            (SignRelatedMisconception, "Inferred: a misconception affecting the handling of negatives."),
            (EntryTopic, "Asserted (not defined): under the open-world assumption 'has no prerequisite' "
                         "cannot be inferred, so the application checks it under a closed-world view."),
            (Learner, "Intentionally empty: learner data is kept outside the ontology (privacy)."),
            (Distractor, "A predicted wrong answer to a question, linked to the misconception that produces it."),
        ]:
            cls.comment = [locstr(text, lang="en")]

    onto.metadata.comment = [locstr(
        "AlgebraPath: ontology for an adaptive ITS on solving linear equations in one unknown (KS3).",
        lang="en")]
    return onto, built


def metrics(onto):
    inds = list(onto.individuals())
    return dict(
        classes=len(list(onto.classes())),
        object_properties=len(list(onto.object_properties())),
        data_properties=len(list(onto.data_properties())),
        individuals=len(inds),
    )


def main():
    OUT_DIR.mkdir(exist_ok=True)
    onto, built = build()
    onto.save(file=str(ASSERTED), format="rdfxml")
    m = metrics(onto)
    print("Ontology metrics:", m)
    if built.collisions:
        print("Distractor collisions (first match kept):", built.collisions)

    if shutil.which("java") is None:
        print("Java not found: skipping HermiT. Install Java to run the reasoner.")
        return 0

    with onto:
        sync_reasoner(infer_property_values=True, debug=0)
    inconsistent = list(default_world.inconsistent_classes())
    print("Consistency:", "consistent" if not inconsistent else f"INCONSISTENT {inconsistent}")

    def members(name):
        return sorted(i.name for i in onto[name].instances())

    def qsort(names):
        return sorted(names, key=lambda n: int(n[1:]) if n[1:].isdigit() else n)

    print("AdvancedTopic:", members("AdvancedTopic"))
    print("Prerequisites of BothSides (inferred):",
          sorted(t.name for t in onto["Topic_BothSides"].INDIRECT_hasPrerequisite
                 if isinstance(t, Thing)))
    print("BracketQuestion:", len(members("BracketQuestion")), qsort(members("BracketQuestion")))
    print("ChallengeQuestion:", len(members("ChallengeQuestion")))
    print("MultiSkillQuestion:", len(members("MultiSkillQuestion")))
    print("DiagnosticQuestion:", len(members("DiagnosticQuestion")))
    print("SignRelatedMisconception:", members("SignRelatedMisconception"))
    onto.save(file=str(INFERRED), format="rdfxml")
    print(f"Saved {ASSERTED.relative_to(HERE)} and {INFERRED.relative_to(HERE)}")
    return 0 if not inconsistent else 1


if __name__ == "__main__":
    sys.exit(main())
