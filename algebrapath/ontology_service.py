"""The only gateway between the application and the OWL ontology.

Loads algebrapath.owl with Owlready2 and answers the competency questions
with SPARQL. No teaching content is hard-coded in Python: topics, questions,
hints, distractors and misconception feedback all come from the OWL file.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Optional

from owlready2 import World

PREFIX = "PREFIX ap: <http://example.org/algebrapath.owl#>\n" \
         "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n" \
         "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "ontology"


@dataclass
class TopicInfo:
    id: str
    label: str
    order: int
    worked_example: str
    kind: str
    prerequisites: list = field(default_factory=list)      # asserted, direct
    all_prerequisites: list = field(default_factory=list)  # transitive closure
    skills: list = field(default_factory=list)
    concepts: list = field(default_factory=list)
    inferred_classes: list = field(default_factory=list)


@dataclass
class QuestionInfo:
    id: str
    topic: str
    equation: str
    answer: Fraction
    answer_text: str
    difficulty: str
    difficulty_rank: int
    skills: list
    inferred_classes: list = field(default_factory=list)


@dataclass
class MisconceptionInfo:
    id: str
    label: str
    feedback: str
    kind: str
    affects: list
    sign_related: bool = False


def _local(iri) -> str:
    s = str(iri)
    return s.split("#")[-1].split(".")[-1]


class OntologyService:
    def __init__(self, path: Optional[Path | str] = None):
        if path is None:
            inferred = DEFAULT_DIR / "algebrapath_inferred.owl"
            path = inferred if inferred.exists() else DEFAULT_DIR / "algebrapath.owl"
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"{self.path} not found. Run: python build_ontology.py")
        self.world = World()
        self.onto = self.world.get_ontology(self.path.as_uri()).load()
        self._load()

    # ------------------------------------------------------------------ SPARQL
    def q(self, query: str):
        return list(self.world.sparql(PREFIX + query))

    def _types(self, ind_name: str, candidates) -> list:
        ind = self.onto[ind_name]
        names = {c.name for c in ind.is_a if hasattr(c, "name")}
        return [c for c in candidates if c in names]

    def _load(self):
        # Topics (CQ1): every individual of type OneStepTopic or MultiStepTopic
        rows = self.q("""
            SELECT ?t ?label ?order ?worked ?kind WHERE {
              { ?t rdf:type ap:OneStepTopic . BIND("OneStep" AS ?kind) }
              UNION { ?t rdf:type ap:MultiStepTopic . BIND("MultiStep" AS ?kind) }
              ?t rdfs:label ?label ; ap:topicOrder ?order ; ap:workedExample ?worked .
            } ORDER BY ?order""")
        self.topics: dict[str, TopicInfo] = {}
        for t, label, order, worked, kind in rows:
            tid = _local(t.iri if hasattr(t, "iri") else t).replace("Topic_", "")
            self.topics[tid] = TopicInfo(tid, str(label), int(order), str(worked), str(kind))

        for tid, info in self.topics.items():
            iri = f"ap:Topic_{tid}"
            info.prerequisites = [_local(r[0].name).replace("Topic_", "") for r in
                                  self.q(f"SELECT ?p WHERE {{ {iri} ap:hasPrerequisite ?p . }}")]
            info.all_prerequisites = sorted(
                {_local(r[0].name).replace("Topic_", "") for r in
                 self.q(f"SELECT ?p WHERE {{ {iri} ap:hasPrerequisite+ ?p . }}")},
                key=lambda x: self.topics[x].order)
            # asserted prerequisites may be stored only once; keep the direct ones
            info.prerequisites = [p for p in info.prerequisites
                                  if not any(p in self.topics[o].all_prerequisites
                                             for o in info.prerequisites if o != p)] or info.prerequisites
            info.prerequisites.sort(key=lambda x: self.topics[x].order)
            info.skills = [r[0].name for r in
                           self.q(f"SELECT ?s WHERE {{ {iri} ap:developsSkill ?s . }}")]
            info.concepts = [str(r[0]) for r in self.q(
                f"SELECT ?l WHERE {{ {iri} ap:involvesConcept ?c . ?c rdfs:label ?l . }}")]
            info.inferred_classes = self._types(f"Topic_{tid}", ["EntryTopic", "AdvancedTopic"])

        # Skills
        self.skills = {r[0].name: str(r[1]) for r in self.q(
            "SELECT ?s ?l WHERE { ?s rdf:type ap:Skill ; rdfs:label ?l . }")}

        # Questions (CQ2)
        rows = self.q("""
            SELECT ?q ?t ?eq ?ans ?d ?rank WHERE {
              ?q rdf:type ap:Question ; ap:belongsToTopic ?t ; ap:equationText ?eq ;
                 ap:correctAnswer ?ans ; ap:hasDifficulty ?d .
              ?d ap:difficultyRank ?rank .
            }""")
        self.questions: dict[str, QuestionInfo] = {}
        for q, t, eq, ans, d, rank in rows:
            skills = [r[0].name for r in
                      self.q(f"SELECT ?s WHERE {{ ap:{q.name} ap:requiresSkill ?s . }}")]
            self.questions[q.name] = QuestionInfo(
                q.name, t.name.replace("Topic_", ""), str(eq), Fraction(str(ans)), str(ans),
                d.name, int(rank), skills,
                self._types(q.name, ["MultiSkillQuestion", "ChallengeQuestion",
                                     "DiagnosticQuestion", "BracketQuestion"]))

        # Misconceptions (CQ4, CQ7)
        self.misconceptions: dict[str, MisconceptionInfo] = {}
        for m, label, fb in self.q("""
            SELECT ?m ?l ?f WHERE { ?m rdf:type ?c . ?c rdfs:subClassOf* ap:Misconception .
                                   ?m rdfs:label ?l ; ap:feedbackText ?f . }"""):
            if m.name in self.misconceptions:
                continue
            affects = [r[0].name for r in
                       self.q(f"SELECT ?s WHERE {{ ap:{m.name} ap:affectsSkill ?s . }}")]
            kind = "Conceptual" if any(c.name == "ConceptualMisconception" for c in m.is_a
                                       if hasattr(c, "name")) else "Procedural"
            self.misconceptions[m.name] = MisconceptionInfo(
                m.name, str(label), str(fb), kind, affects,
                "Skill_HandleNegatives" in affects)

        # Distractors (CQ3)
        self.distractors: dict[str, list] = {qid: [] for qid in self.questions}
        for q, val, m, working in self.q("""
            SELECT ?q ?v ?m ?w WHERE { ?q ap:hasDistractor ?d . ?d ap:distractorValue ?v ;
                                       ap:indicatesMisconception ?m ; ap:workingShown ?w . }"""):
            self.distractors[q.name].append((Fraction(str(val)), m.name, str(working)))

        # Stable reading order for skills: by the first question that needs them,
        # skills no question assesses (e.g. Check by substitution) last.
        first = {}
        for q in sorted(self.questions.values(), key=lambda q: int(q.id[1:])):
            for sk in q.skills:
                first.setdefault(sk, int(q.id[1:]))
        rank = lambda sk: (first.get(sk, 999), self.skills.get(sk, sk))
        self.skills = dict(sorted(self.skills.items(), key=lambda kv: rank(kv[0])))
        for info in self.topics.values():
            info.skills.sort(key=rank)

        # Hints (CQ5)
        self.hints: dict[str, list] = {tid: [] for tid in self.topics}
        for t, level, text in self.q("""
            SELECT ?t ?lvl ?txt WHERE { ?t ap:hasHint ?h . ?h ap:hintLevel ?lvl ; ap:hintText ?txt . }
            ORDER BY ?lvl"""):
            self.hints[t.name.replace("Topic_", "")].append((int(level), str(text)))
        for tid in self.hints:
            self.hints[tid].sort()

    # --------------------------------------------------------------- Accessors
    def topic_sequence(self) -> list[str]:
        return [t.id for t in sorted(self.topics.values(), key=lambda t: t.order)]

    def entry_topics(self) -> list[str]:
        """Closed-world check: topics with no stated prerequisite."""
        return [t for t in self.topic_sequence() if not self.topics[t].prerequisites]

    def questions_for(self, topic: str) -> list[QuestionInfo]:
        return sorted((q for q in self.questions.values() if q.topic == topic),
                      key=lambda q: int(q.id[1:]))

    def hints_for(self, topic: str) -> list[str]:
        return [text for _, text in self.hints.get(topic, [])]

    def diagnose(self, question_id: str, value: Fraction) -> Optional[tuple]:
        """Return (misconception_id, working) if the value is a known distractor."""
        for v, mid, working in self.distractors.get(question_id, []):
            if v == value:
                return mid, working
        return None

    def defined_class_members(self, cls: str) -> list[str]:
        c = self.onto[cls]
        return sorted(i.name for i in c.instances()) if c is not None else []
