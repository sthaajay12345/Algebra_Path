"""Optional, guard-railed generative-AI hint (FR10).

* Off unless OPENAI_API_KEY is set (or a client is injected for testing).
* Grounded: the prompt contains the equation, the topic's worked example from
  the ontology and any diagnosed misconception. Nothing about the learner
  (no nickname, no history) is sent.
* Guardrail: any reply that states the answer, or a final 'x = ...', is
  rejected and the ontology hint is used instead. Network errors fall back too.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from fractions import Fraction
from typing import Callable, Optional

MAX_LEN = 400

_FINAL_X = re.compile(r"\bx\s*(=|is|equals|:)\s*[-−+]?\s*\d", re.I)
_ANSWER_PHRASE = re.compile(r"\b(the\s+)?(answer|solution)\s+(is|=|will be)\b", re.I)
_NUM = re.compile(r"[-−]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?")


def _numbers(text: str) -> set[Fraction]:
    out = set()
    for tok in _NUM.findall(text):
        t = tok.replace("−", "-").replace(" ", "")
        try:
            out.add(Fraction(t.split("/")[0]) / Fraction(t.split("/")[1]) if "/" in t else Fraction(t))
        except (ValueError, ZeroDivisionError):
            pass
    return out


def is_safe_hint(text: str, answer: Fraction, equation: str) -> bool:
    if not text or len(text) > MAX_LEN:
        return False
    if _FINAL_X.search(text) or _ANSWER_PHRASE.search(text):
        return False
    # The answer must not appear as a number unless it is already in the equation.
    if answer in _numbers(text) and answer not in _numbers(equation):
        return False
    if abs(answer) in _numbers(text) and abs(answer) not in _numbers(equation):
        return False
    return "?" in text  # Socratic: it must ask the learner something


def build_prompt(equation: str, topic_label: str, worked_example: str,
                 misconception: Optional[str] = None) -> str:
    p = (f"You are a patient maths tutor for a 12-year-old. The pupil is solving the equation "
         f"{equation} (topic: {topic_label}).\n"
         f"Here is a worked example for this topic, for your reference only:\n{worked_example}\n")
    if misconception:
        p += f"The pupil's last wrong answer suggests this misconception: {misconception}.\n"
    p += ("Write ONE short guiding question (max 2 sentences) that helps them take the next step. "
          "Never give the answer, never write 'x =' with a number, never solve it for them.")
    return p


def openai_client(prompt: str) -> str:  # pragma: no cover - needs network
    key = os.environ["OPENAI_API_KEY"]
    body = json.dumps({
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 120, "temperature": 0.3,
    }).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"].strip()


def default_client() -> Optional[Callable[[str], str]]:
    return openai_client if os.environ.get("OPENAI_API_KEY") else None


def llm_hint(question, topic, fallback: str, misconception_label: Optional[str] = None,
             client: Optional[Callable[[str], str]] = None) -> tuple[str, str]:
    """Return (hint_text, source) where source is 'llm' or 'ontology'."""
    client = client or default_client()
    if client is None:
        return fallback, "ontology"
    try:
        text = client(build_prompt(question.equation, topic.label, topic.worked_example,
                                   misconception_label))
    except Exception:
        return fallback, "ontology"
    if is_safe_hint(text, question.answer, question.equation):
        return text, "llm"
    return fallback, "ontology"
