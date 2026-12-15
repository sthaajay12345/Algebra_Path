"""Simulated-learner evaluation of three sequencing policies (Section 4.6).

Each simulated learner has a hidden knowledge state per topic. They learn a
topic with probability 0.25 per practice opportunity when they truly know its
prerequisites (0.04 otherwise). Knowing a topic, they answer correctly with
probability 0.9 (slip 0.1); not knowing it, they guess correctly with 0.2.
When wrong, they give a misconception-style answer 65% of the time.

    python evaluation/simulate.py [--learners 500] [--budget 40] [--seed 7]
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from algebrapath.learner_model import MASTERED, LearnerModel  # noqa: E402
from algebrapath.ontology_service import OntologyService  # noqa: E402
from algebrapath.tutor import Tutor  # noqa: E402

P_LEARN, P_LEARN_NO_PREREQ = 0.25, 0.04
SLIP, GUESS, P_MISCONCEPTION = 0.10, 0.20, 0.65
INITIAL_KNOWN = dict(OneStepAddSub=0.45, OneStepMulDiv=0.35, TwoStep=0.15, Brackets=0.05, BothSides=0.05)


class SimLearner:
    def __init__(self, rng: random.Random, onto: OntologyService):
        self.rng, self.onto = rng, onto
        self.known = {t: rng.random() < p for t, p in INITIAL_KNOWN.items()}
        # Knowing a later topic without its prerequisites is implausible
        for t in onto.topic_sequence():
            if not all(self.known[p] for p in onto.topics[t].prerequisites):
                self.known[t] = False

    def answer(self, q):
        if self.rng.random() < (1 - SLIP if self.known[q.topic] else GUESS):
            value = q.answer
        else:
            ds = self.onto.distractors[q.id]
            if ds and self.rng.random() < P_MISCONCEPTION:
                value = self.rng.choice(ds)[0]
            else:
                value = q.answer + self.rng.choice([-3, -2, -1, 1, 2, 3, 7])
        self._learn(q.topic)
        return value

    def _learn(self, topic):
        if self.known[topic]:
            return
        prereqs_ok = all(self.known[p] for p in self.onto.topics[topic].prerequisites)
        if self.rng.random() < (P_LEARN if prereqs_ok else P_LEARN_NO_PREREQ):
            self.known[topic] = True


def run_policy(policy: str, onto, tutor, n_learners: int, budget: int, seed: int):
    all_q = sorted(onto.questions.values(), key=lambda q: int(q.id[1:]))
    out = dict(all5=0, topics=[], to_all5=[], wasted=[], agree=[], select_ms=[])
    for i in range(n_learners):
        rng = random.Random(seed * 100003 + i)       # same learners for every policy
        sim = SimLearner(rng, onto)
        pick_rng = random.Random(seed * 7 + i)
        L = LearnerModel("sim")
        wasted, reached = 0, None
        for n in range(budget):
            t0 = time.perf_counter()
            if policy == "adaptive":
                q = tutor.next_question(L).question
            elif policy == "fixed":
                q = all_q[n % len(all_q)]
            else:
                q = pick_rng.choice(all_q)
            out["select_ms"].append((time.perf_counter() - t0) * 1000)
            if sim.known[q.topic] and q.difficulty in ("Easy", "Medium"):
                wasted += 1
            tutor.mark(L, q.id, sim.answer(q), 0)
            if reached is None and all(sim.known.values()):
                reached = n + 1
        learned = sum(sim.known.values())
        out["topics"].append(learned)
        out["wasted"].append(wasted)
        if learned == 5:
            out["all5"] += 1
            out["to_all5"].append(reached)
        out["agree"].append(statistics.mean(
            (L.p_topic(t) >= MASTERED) == sim.known[t] for t in sim.known))
    return dict(
        all5=100 * out["all5"] / n_learners,
        mean_topics=statistics.mean(out["topics"]),
        median_to_all5=statistics.median(out["to_all5"]) if out["to_all5"] else float("nan"),
        wasted=statistics.mean(out["wasted"]),
        agreement=100 * statistics.mean(out["agree"]),
        select_ms=statistics.mean(out["select_ms"]),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--learners", type=int, default=500)
    ap.add_argument("--budget", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    t0 = time.perf_counter()
    onto = OntologyService()
    load_ms = (time.perf_counter() - t0) * 1000
    tutor = Tutor(onto)
    results = {p: run_policy(p, onto, tutor, args.learners, args.budget, args.seed)
               for p in ("adaptive", "fixed", "random")}

    names = {"adaptive": "Adaptive (AlgebraPath)", "fixed": "Fixed sequence", "random": "Random"}
    rows = [("Learners who learned all 5 topics (%)", "all5", "{:.1f}"),
            ("Mean topics learned (of 5)", "mean_topics", "{:.2f}"),
            ("Median questions to learn all 5 (successful only)", "median_to_all5", "{:.0f}"),
            ("Mean 'wasted' easy/medium questions on known topics", "wasted", "{:.1f}"),
            ("Mastery judgement matches hidden truth (%)", "agreement", "{:.1f}"),
            ("Mean question-selection time (ms)", "select_ms", "{:.3f}")]
    print(f"{args.learners} simulated learners per policy, {args.budget}-question budget, seed {args.seed}")
    print(f"Ontology load time: {load_ms:.0f} ms\n")
    print(f"{'Measure':56s}" + "".join(f"{names[p]:>24s}" for p in results))
    for label, key, f in rows:
        print(f"{label:56s}" + "".join(f"{f.format(results[p][key]):>24s}" for p in results))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.4))
    colors = ["#3a5bd9", "#9aa3b5", "#d9a03a"]
    for ax, (label, key) in zip(axes, [("Learned all 5 topics (%)", "all5"),
                                       ("Mean topics learned", "mean_topics"),
                                       ("Mastery judgement accuracy (%)", "agreement")]):
        vals = [results[p][key] for p in results]
        ax.bar([names[p].split(" (")[0] for p in results], vals, color=colors)
        ax.set_title(label, fontsize=10)
        for x, v in enumerate(vals):
            ax.text(x, v, f"{v:.1f}" if key != "mean_topics" else f"{v:.2f}",
                    ha="center", va="bottom", fontsize=9)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8)
    fig.tight_layout()
    out = Path(__file__).resolve().parent / "simulation_results.png"
    fig.savefig(out, dpi=150)
    print(f"\nChart saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
