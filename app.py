"""AlgebraPath web interface (Flask).

    python app.py            then open http://127.0.0.1:5000
"""
from __future__ import annotations

import os
import secrets
from dataclasses import asdict
from pathlib import Path

from flask import (Flask, flash, jsonify, redirect, render_template, request, session,
                   url_for)

from algebrapath import llm_hints
from algebrapath.learner_model import LearnerStore, valid_nickname
from algebrapath.ontology_service import OntologyService
from algebrapath.question_bank import parse_answer
from algebrapath.tutor import Tutor

HERE = Path(__file__).resolve().parent


def _secret_key() -> str:
    if os.environ.get("ALGEBRAPATH_SECRET"):
        return os.environ["ALGEBRAPATH_SECRET"]
    p = HERE / "data" / ".secret_key"
    p.parent.mkdir(exist_ok=True)
    if not p.exists():
        p.write_text(secrets.token_hex(32))
    return p.read_text().strip()


def create_app(onto_path=None, data_dir=None, llm_client=None, testing=False) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY="test" if testing else _secret_key(), TESTING=testing)
    onto = OntologyService(onto_path)
    tutor = Tutor(onto)
    store = LearnerStore(data_dir)
    app.extensions["algebrapath"] = dict(onto=onto, tutor=tutor, store=store)

    def learner():
        nick = session.get("nickname")
        return store.load(nick) if nick else None

    @app.context_processor
    def inject():
        return dict(nickname=session.get("nickname"),
                    skill_names=onto.skills, topics_meta=onto.topics)

    # ------------------------------------------------------------- sign in
    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "POST":
            nick = (request.form.get("nickname") or "").strip()
            if not valid_nickname(nick):
                flash("Please choose a nickname of 3 to 16 letters or numbers, with no spaces. "
                      "Don't use your real name.", "error")
                return render_template("index.html"), 400
            session.clear()
            session["nickname"] = nick
            return redirect(url_for("practice"))
        if session.get("nickname"):
            return redirect(url_for("dashboard"))
        return render_template("index.html")

    @app.route("/signout")
    def signout():
        session.clear()
        return redirect(url_for("index"))

    # ------------------------------------------------------------ practice
    @app.route("/practice")
    def practice():
        L = learner()
        if not L:
            return redirect(url_for("index"))
        if "current" not in session:
            sel = tutor.next_question(L)
            session.update(current=sel.question.id, topic=sel.topic, reason=sel.reason,
                           mode=sel.mode, hints_used=0, hints_shown=[], last_misc=None)
        q = onto.questions[session["current"]]
        topic = onto.topics[q.topic]
        return render_template("practice.html", q=q, topic=topic, reason=session["reason"],
                               mode=session["mode"], p=L.p_topic(q.topic),
                               hints_shown=session.get("hints_shown", []),
                               max_hints=len(onto.hints_for(q.topic)),
                               n=L.question_count + 1, streak=L.streak,
                               error=request.args.get("error"))

    @app.route("/hint", methods=["POST"])
    def hint():
        if "current" not in session:
            return jsonify(error="no question"), 400
        q = onto.questions[session["current"]]
        topic = onto.topics[q.topic]
        ladder = onto.hints_for(q.topic)
        used = session.get("hints_used", 0)
        if used >= len(ladder):
            return jsonify(level=used, text=None, done=True)
        text, source = ladder[used], "ontology"
        if used == 0:
            text, source = llm_hints.llm_hint(q, topic, ladder[0], session.get("last_misc"),
                                              client=llm_client)
        used += 1
        shown = session.get("hints_shown", []) + [dict(level=used, text=text, source=source)]
        session.update(hints_used=used, hints_shown=shown)
        return jsonify(level=used, text=text, source=source, done=used >= len(ladder))

    @app.route("/answer", methods=["POST"])
    def answer():
        L = learner()
        if not L or "current" not in session:
            return redirect(url_for("index"))
        value = parse_answer(request.form.get("answer", ""))
        if value is None:  # invalid input is not recorded
            return redirect(url_for("practice", error="1"))
        fb = tutor.mark(L, session["current"], value, session.get("hints_used", 0))
        store.save(L)
        q = onto.questions[session["current"]]
        session["feedback"] = dict(asdict(fb), question=q.id, equation=q.equation,
                                   given=request.form.get("answer", "").strip(),
                                   topic=q.topic, hints_used=session.get("hints_used", 0))
        session["last_misc"] = fb.misconception_label or None
        for k in ("current", "topic", "reason", "mode", "hints_used", "hints_shown"):
            session.pop(k, None)
        return redirect(url_for("feedback"))

    @app.route("/feedback")
    def feedback():
        L = learner()
        fb = session.get("feedback")
        if not L or not fb:
            return redirect(url_for("practice"))
        return render_template("feedback.html", fb=fb, topic=onto.topics[fb["topic"]],
                               complete=tutor.is_complete(L))

    # ----------------------------------------------------------- dashboard
    @app.route("/dashboard")
    def dashboard():
        L = learner()
        if not L:
            return redirect(url_for("index"))
        mistakes = sorted(((onto.misconceptions[m], c) for m, c in L.misconception_counts.items()
                           if m in onto.misconceptions), key=lambda x: -x[1])
        recent = list(reversed(L.history[-8:]))
        return render_template("dashboard.html", L=L, path=tutor.topic_states(L),
                               skills=[(s, onto.skills[s], L.p_skill(s)) for s in onto.skills],
                               mistakes=mistakes, recent=recent,
                               complete=tutor.is_complete(L),
                               current=tutor.current_topic(L))

    @app.route("/reset", methods=["POST"])
    def reset():
        nick = session.get("nickname")
        if nick:
            store.delete(nick)
        session.clear()
        if nick:
            session["nickname"] = nick
        flash("Your progress has been deleted. You are starting fresh.", "info")
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------ topic map
    @app.route("/topics")
    def topics():
        L = learner()
        states = {s["id"]: s for s in tutor.topic_states(L)} if L else {}
        rows = []
        for tid in tutor.sequence:
            t = onto.topics[tid]
            qs = onto.questions_for(tid)
            rows.append(dict(t=t, n_questions=len(qs), hints=onto.hints_for(tid),
                             state=states.get(tid),
                             misconceptions=sorted({onto.misconceptions[m].label
                                                    for q in qs for _, m, _ in onto.distractors[q.id]}),
                             challenge=sum("ChallengeQuestion" in q.inferred_classes for q in qs),
                             multiskill=sum("MultiSkillQuestion" in q.inferred_classes for q in qs)))
        return render_template("topics.html", rows=rows,
                               sign_related=[m.label for m in onto.misconceptions.values()
                                             if m.sign_related],
                               path=onto.path.name)

    return app


if __name__ == "__main__":
    create_app().run(debug=False, port=int(os.environ.get("PORT", 5000)))
