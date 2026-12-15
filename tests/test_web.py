"""Web layer (3 tests)."""
import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(data_dir=tmp_path, testing=True)
    return app.test_client(), app


def test_end_to_end_flow(client):
    c, app = client
    assert c.post("/", data={"nickname": "Sam8"}).status_code == 302
    page = c.get("/practice")
    assert page.status_code == 200 and b"Why this question?" in page.data
    with c.session_transaction() as s:
        qid = s["current"]
    q = app.extensions["algebrapath"]["onto"].questions[qid]
    hint = c.post("/hint").get_json()
    assert hint["level"] == 1 and hint["text"]
    r = c.post("/answer", data={"answer": q.answer_text}, follow_redirects=True)
    assert b"Correct" in r.data
    assert c.get("/dashboard").status_code == 200
    assert b"(inferred)" in c.get("/topics").data


def test_invalid_answer_not_recorded(client):
    c, app = client
    c.post("/", data={"nickname": "Sam8"})
    c.get("/practice")
    r = c.post("/answer", data={"answer": "2x"})
    assert "error=1" in r.headers["Location"]
    store = app.extensions["algebrapath"]["store"]
    assert store.load("Sam8").question_count == 0


def test_unsafe_nickname_rejected(client):
    c, _ = client
    for nick in ["Sam Smith", "<script>", "sam@school.uk", "ab", ""]:
        assert c.post("/", data={"nickname": nick}).status_code == 400, nick
