
"""AlgebraPath Intelligent Tutoring System.

Run using:
    streamlit run app.py
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import streamlit as st

from algebrapath import llm_hints
from algebrapath.learner_model import LearnerStore, valid_nickname
from algebrapath.ontology_service import OntologyService
from algebrapath.question_bank import parse_answer
from algebrapath.tutor import Tutor


# ==================================================
# 1. APPLICATION CONFIGURATION
# ==================================================

HERE = Path(__file__).resolve().parent

st.set_page_config(
    page_title="AlgebraPath ITS",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.title("📘 AlgebraPath")
st.caption("Ontology-Based Intelligent Tutoring System")


# ==================================================
# 2. INITIALISE ONTOLOGY AND TUTOR
# ==================================================

@st.cache_resource
def load_services():
    ontology = OntologyService()
    tutor = Tutor(ontology)
    return ontology, tutor


try:
    with st.spinner("Loading AlgebraPath knowledge base..."):
        onto, tutor = load_services()

    store = LearnerStore()

except Exception as error:
    st.error("Unable to initialise AlgebraPath.")
    st.exception(error)
    st.stop()


# ==================================================
# 3. SESSION MANAGEMENT
# ==================================================

defaults = {
    "nickname": None,
    "current": None,
    "topic": None,
    "reason": "",
    "mode": "",
    "hints_used": 0,
    "hints_shown": [],
    "feedback": None,
    "last_misc": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def clear_question():
    st.session_state.current = None
    st.session_state.topic = None
    st.session_state.reason = ""
    st.session_state.mode = ""
    st.session_state.hints_used = 0
    st.session_state.hints_shown = []


# ==================================================
# 4. LOGIN PAGE
# ==================================================

if not st.session_state.nickname:

    st.header("Welcome to AlgebraPath")

    st.write(
        "An intelligent tutoring system designed to "
        "improve algebra skills through personalised "
        "learning, adaptive questions and feedback."
    )

    with st.form("login_form"):

        nickname = st.text_input(
            "Enter your nickname",
            placeholder="Learner123"
        )

        login = st.form_submit_button(
            "Start Learning",
            use_container_width=True
        )

    if login:

        nickname = nickname.strip()

        if valid_nickname(nickname):
            st.session_state.nickname = nickname
            st.rerun()

        else:
            st.error(
                "Please enter 3 to 16 letters or numbers "
                "without spaces. Do not use your real name."
            )

    st.stop()


# ==================================================
# 5. LOAD LEARNER PROFILE
# ==================================================

L = store.load(st.session_state.nickname)


# ==================================================
# 6. SIDEBAR NAVIGATION
# ==================================================

with st.sidebar:

    st.header("📘 AlgebraPath")

    st.success(
        f"Welcome, {st.session_state.nickname}"
    )

    page = st.radio(
        "Navigation",
        [
            "Practice",
            "Dashboard",
            "Topic Map"
        ]
    )

    st.divider()

    st.caption("Intelligent Tutoring System")

    if st.button(
        "Sign Out",
        use_container_width=True
    ):
        st.session_state.clear()
        st.rerun()


# ==================================================
# 7. ADAPTIVE PRACTICE PAGE
# ==================================================

if page == "Practice":

    st.header("Adaptive Algebra Practice")

    # Display feedback from previous answer
    if st.session_state.feedback is not None:

        fb = st.session_state.feedback

        st.subheader("Answer Feedback")

        st.write(
            f"Equation: {fb.get('equation', '')}"
        )

        st.write(
            f"Your answer: {fb.get('given', '')}"
        )

        if fb.get("correct"):
            st.success("Correct answer! Well done.")
        else:
            st.error("Incorrect answer. Keep practising.")

        if fb.get("misconception_label"):

            st.warning(
                "Detected misconception: "
                + fb["misconception_label"]
            )

        with st.expander("Detailed Learning Feedback"):
            st.write(fb)

        if tutor.is_complete(L):

            st.success(
                "Congratulations! You have completed "
                "the learning pathway."
            )

        if st.button(
            "Continue",
            use_container_width=True
        ):

            st.session_state.feedback = None
            clear_question()
            st.rerun()

        st.stop()


    # Check learning completion
    if tutor.is_complete(L):

        st.success(
            "Congratulations! All learning topics "
            "have been completed."
        )

        st.info(
            "Visit your Dashboard to review your progress."
        )

        st.stop()


    # Select adaptive question
    if st.session_state.current is None:

        selection = tutor.next_question(L)

        st.session_state.current = selection.question.id
        st.session_state.topic = selection.topic
        st.session_state.reason = selection.reason
        st.session_state.mode = selection.mode
        st.session_state.hints_used = 0
        st.session_state.hints_shown = []


    q = onto.questions[st.session_state.current]
    topic = onto.topics[q.topic]


    # Learner performance metrics
    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Question Number",
        L.question_count + 1
    )

    col2.metric(
        "Current Streak",
        L.streak
    )

    col3.metric(
        "Topic Mastery",
        f"{L.p_topic(q.topic):.0%}"
    )

    mastery = float(L.p_topic(q.topic))

    st.progress(
        max(0.0, min(1.0, mastery))
    )

    st.info(
        str(st.session_state.reason)
    )

    st.caption(
        f"Learning mode: {st.session_state.mode}"
    )

    st.divider()

    st.subheader("Solve the following equation")

    st.markdown(f"## {q.equation}")


    # Answer submission
    with st.form(
        "answer_form",
        clear_on_submit=True
    ):

        answer = st.text_input(
            "Enter your answer"
        )

        submit = st.form_submit_button(
            "Submit Answer",
            use_container_width=True
        )

    if submit:

        value = parse_answer(answer)

        if value is None:

            st.error(
                "Invalid answer. Please enter "
                "a valid numerical answer."
            )

        else:

            fb = tutor.mark(
                L,
                q.id,
                value,
                st.session_state.hints_used
            )

            store.save(L)

            st.session_state.feedback = dict(
                asdict(fb),
                question=q.id,
                equation=q.equation,
                given=answer.strip(),
                topic=q.topic,
                hints_used=st.session_state.hints_used
            )

            st.session_state.last_misc = (
                fb.misconception_label or None
            )

            clear_question()

            st.rerun()


    # ==================================================
    # 8. INTELLIGENT HINT SYSTEM
    # ==================================================

    st.divider()

    st.subheader("Need Help?")

    ladder = onto.hints_for(q.topic)

    st.caption(
        f"Hints used: {st.session_state.hints_used}"
        f" / {len(ladder)}"
    )

    if st.button(
        "💡 Get Hint",
        disabled=(
            st.session_state.hints_used >= len(ladder)
        )
    ):

        used = st.session_state.hints_used

        text = ladder[used]
        source = "ontology"

        if used == 0:

            try:

                text, source = llm_hints.llm_hint(
                    q,
                    topic,
                    ladder[0],
                    st.session_state.last_misc,
                    client=None
                )

            except Exception:

                text = ladder[0]
                source = "ontology"

        st.session_state.hints_used += 1

        st.session_state.hints_shown.append({
            "level": used + 1,
            "text": text,
            "source": source
        })

        st.rerun()

    for hint in st.session_state.hints_shown:

        st.info(
            f"Hint {hint['level']}: {hint['text']}"
        )

        st.caption(
            f"Source: {hint['source']}"
        )


# ==================================================
# 9. LEARNER DASHBOARD
# ==================================================

elif page == "Dashboard":

    st.header("Learner Progress Dashboard")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Questions Attempted",
        L.question_count
    )

    col2.metric(
        "Current Streak",
        L.streak
    )

    col3.metric(
        "Learning Status",
        "Complete" if tutor.is_complete(L)
        else "In Progress"
    )

    st.divider()

    st.subheader("Topic Progress")

    st.dataframe(
        tutor.topic_states(L),
        use_container_width=True
    )

    st.subheader("Skill Mastery")

    for skill_id, skill_name in onto.skills.items():

        probability = float(
            L.p_skill(skill_id)
        )

        st.write(
            f"{skill_name}: {probability:.1%}"
        )

        st.progress(
            max(0.0, min(1.0, probability))
        )


    # Misconception analysis
    st.subheader("Detected Misconceptions")

    mistakes = sorted(
        (
            (onto.misconceptions[m], count)
            for m, count in L.misconception_counts.items()
            if m in onto.misconceptions
        ),
        key=lambda item: -item[1]
    )

    if mistakes:

        for misconception, count in mistakes:

            st.warning(
                f"{misconception.label}: "
                f"{count} occurrence(s)"
            )

    else:

        st.success(
            "No misconceptions recorded yet."
        )


    # Recent learning history
    st.subheader("Recent Learning History")

    recent = list(
        reversed(L.history[-8:])
    )

    if recent:

        st.write(recent)

    else:

        st.info(
            "Complete practice questions "
            "to generate your learning history."
        )


    # Reset progress
    st.divider()

    st.subheader("Reset Learning Progress")

    confirm = st.checkbox(
        "I understand that my learning progress "
        "will be permanently deleted."
    )

    if st.button(
        "Reset Progress",
        disabled=not confirm
    ):

        store.delete(
            st.session_state.nickname
        )

        clear_question()

        st.session_state.feedback = None
        st.session_state.last_misc = None

        st.rerun()


# ==================================================
# 10. ONTOLOGY TOPIC MAP
# ==================================================

elif page == "Topic Map":

    st.header("Ontology-Based Learning Pathway")

    st.write(
        "Explore algebra topics, knowledge relationships, "
        "learning hints and common misconceptions."
    )

    for tid in tutor.sequence:

        topic = onto.topics[tid]
        questions = onto.questions_for(tid)

        topic_name = getattr(
            topic,
            "label",
            tid
        )

        with st.expander(str(topic_name)):

            st.write(
                f"Available questions: {len(questions)}"
            )

            mastery = float(
                L.p_topic(tid)
            )

            st.write(
                f"Current mastery: {mastery:.1%}"
            )

            st.progress(
                max(0.0, min(1.0, mastery))
            )

            challenge = sum(
                "ChallengeQuestion" in q.inferred_classes
                for q in questions
            )

            multiskill = sum(
                "MultiSkillQuestion" in q.inferred_classes
                for q in questions
            )

            col1, col2 = st.columns(2)

            col1.metric(
                "Challenge Questions",
                challenge
            )

            col2.metric(
                "Multi-Skill Questions",
                multiskill
            )

            st.subheader("Learning Hints")

            for hint in onto.hints_for(tid):

                st.write(hint)

            st.subheader("Common Misconceptions")

            misconceptions = sorted({
                onto.misconceptions[m].label
                for q in questions
                for _, m, _ in onto.distractors[q.id]
                if m in onto.misconceptions
            })

            for misconception in misconceptions:

                st.write(misconception)

    st.divider()

    st.caption(
        f"Ontology file: {onto.path.name}"
    )


# ==================================================
# END OF APPLICATION
# ==================================================
