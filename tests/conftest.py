import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from algebrapath.ontology_service import OntologyService  # noqa: E402
from algebrapath.tutor import Tutor  # noqa: E402


@pytest.fixture(scope="session")
def onto():
    asserted = ROOT / "ontology" / "algebrapath.owl"
    if not asserted.exists():
        import build_ontology
        build_ontology.main()
    return OntologyService()


@pytest.fixture
def tutor(onto):
    return Tutor(onto)
