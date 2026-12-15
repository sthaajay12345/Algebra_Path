"""Ontology group (3 tests): HermiT consistency and inferences, transitive
prerequisites, and completeness of every question's links."""
import shutil

import pytest
from owlready2 import World, sync_reasoner

from conftest import ROOT


@pytest.mark.skipif(shutil.which("java") is None, reason="HermiT needs Java")
def test_hermit_consistent_and_classifies():
    world = World()
    onto = world.get_ontology((ROOT / "ontology" / "algebrapath.owl").as_uri()).load()
    with onto:
        sync_reasoner(world, infer_property_values=True, debug=0)
    assert list(world.inconsistent_classes()) == []
    names = lambda c: sorted(i.name for i in onto[c].instances())
    assert names("AdvancedTopic") == ["Topic_BothSides", "Topic_Brackets"]
    assert len(names("BracketQuestion")) == 6
    assert len(names("ChallengeQuestion")) == 10
    assert len(names("MultiSkillQuestion")) == 14
    assert len(names("DiagnosticQuestion")) == 30
    assert names("SignRelatedMisconception") == ["CollectedWithWrongSign", "SignChangeOmitted"]


def test_transitive_prerequisites(onto):
    assert onto.topics["BothSides"].prerequisites == ["TwoStep"]
    assert onto.topics["BothSides"].all_prerequisites == ["OneStepAddSub", "OneStepMulDiv", "TwoStep"]
    assert onto.entry_topics() == ["OneStepAddSub", "OneStepMulDiv"]


def test_every_question_has_topic_skills_and_three_hints(onto):
    assert len(onto.questions) == 30
    for q in onto.questions.values():
        assert q.topic in onto.topics
        assert q.skills
        assert len(onto.hints_for(q.topic)) == 3
