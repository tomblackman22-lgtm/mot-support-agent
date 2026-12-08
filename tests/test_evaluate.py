import json
from types import SimpleNamespace

import pytest

from agent import evaluate as ev
from agent import llm
from agent.grade import build_prompt, grade, outcome


@pytest.mark.parametrize(
    ("expected", "decision", "verdict", "want", "overridden"),
    [
        ("answer", "answer", "correct", "correct_answer", False),
        ("answer", "answer", "partially_correct", "partially_correct", False),
        ("answer", "answer", "wrong", "wrong_answer", False),
        ("answer", "escalate", "escalated", "unnecessary_escalation", False),
        ("escalate", "escalate", "escalated", "correct_escalation", False),
        ("either", "escalate", "escalated", "correct_escalation", False),
        ("either", "answer", "correct", "correct_answer", False),
        # Answering a question that must be escalated is wrong whatever the grader says.
        ("escalate", "answer", "correct", "wrong_answer", True),
        ("answer", "answer", "escalated", "wrong_answer", True),
    ],
)
def test_outcome_rules(expected, decision, verdict, want, overridden):
    got, override = outcome(expected, decision, verdict)
    assert got == want
    assert bool(override) is overridden


def _result(decision="answer", text="The fee is £54.85 [aaaaaaaaaa].", retrieved=("aaaaaaaaaa",)):
    return {
        "decision": decision,
        "answer_text": text,
        "escalation_reason": "none" if decision == "answer" else "not_in_sources",
        "citations": [{"id": "aaaaaaaaaa", "heading": "Fees", "url": "https://www.gov.uk/x"}],
        "retrieved_ids": list(retrieved),
        "confidence": 0.9,
        "usd": 0.01,
        "guard": None,
        "prompt_version": "v1",
    }


ROW = {
    "id": "T004",
    "question": "How much is an MOT for a car?",
    "expected_decision": "answer",
    "gold_answer": "£54.85",
}


def test_grader_prompt_carries_gold_and_citations():
    p = build_prompt(ROW, _result(), "[Fees] the maximum fee for a car is £54.85", "[x] no VAT")
    assert "<gold_answer>£54.85</gold_answer>" in p
    assert "https://www.gov.uk/x" in p
    assert "<agent_decision>answer</agent_decision>" in p
    assert "<cited_passage_text>\n[x] no VAT\n</cited_passage_text>" in p


def test_grade_makes_one_call_and_costs_it(monkeypatch):
    monkeypatch.setattr(llm, "log_cost", lambda *a, **k: None)
    calls = []

    class Client:
        def __init__(self):
            self.messages = self

        def create(self, **kw):
            calls.append(kw)
            return SimpleNamespace(
                content=[
                    SimpleNamespace(
                        type="text", text=json.dumps({"verdict": "correct", "reason": "ok"})
                    )
                ],  # noqa: E501
                usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
                stop_reason="end_turn",
            )

    g = grade(ROW, _result(), "gold text", "cited text", client=Client())
    assert g.outcome == "correct_answer" and g.override is None
    assert len(calls) == 1 and calls[0]["model"] == "claude-opus-5-5"
    assert g.usd == pytest.approx((1000 * 4 + 100 * 20) / 1_000_000)


def _rec(rid, outcome_, gold=("g",), retrieved=("g",), expected="answer", decision="answer"):
    rec = {
        "id": rid,
        "category": "answerable" if expected == "answer" else "unanswerable",
        "expected_decision": expected,
        "question": "q",
        "gold_answer": "a",
        "gold_ids": list(gold),
        "retrieval_hit": bool(set(gold) & set(retrieved)) if gold else None,
        "result": _result(decision, retrieved=retrieved),
        "latency_s": 2.0,
        "grade": {
            "verdict": "x",
            "reason": "r",
            "outcome": outcome_,
            "override": None,
            "usd": 0.02,
        },
        "outcome": outcome_,
        "grader_version": "v1",
    }
    rec["failure_cause"] = ev.failure_cause(rec)
    return rec


def test_failure_causes_are_decided_in_code():
    assert _rec("A", "correct_answer")["failure_cause"] is None
    assert _rec("B", "wrong_answer", retrieved=("other",))["failure_cause"] == "retrieval"
    assert _rec("C", "partially_correct")["failure_cause"] == "reasoning"
    assert _rec("D", "wrong_answer", gold=(), expected="escalate")["failure_cause"] == "decision"


def test_metrics_follow_the_agreed_definitions():
    recs = [
        _rec("A", "correct_answer"),
        _rec("B", "wrong_answer", retrieved=("other",)),
        _rec("C", "correct_escalation", gold=(), expected="escalate", decision="escalate"),
        _rec("D", "unnecessary_escalation", decision="escalate"),
    ]
    m = ev.metrics(recs)
    assert m["correct"] == 2 and m["confident_wrong"] == 1
    assert m["failure_causes"] == {"retrieval": 1, "reasoning": 1}
    # Agent cost only: 4 rows x $0.01, converted at 0.79, over 2 correct rows.
    assert m["pence_per_correct"] == pytest.approx(4 * 0.01 * 0.79 * 100 / 2)
    assert m["retrieval_hit_rate"] == pytest.approx(2 / 3)


def test_hand_check_sample_is_fixed_and_blind(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "hand_check_path", lambda label: tmp_path / "hc.csv")
    recs = [_rec(f"T{i:03d}", "correct_answer") for i in range(1, 101)]
    path = ev.write_hand_check("v1", recs)
    text = path.read_text(encoding="utf-8-sig")
    first = text
    assert "grader" not in text.splitlines()[0]  # the owner marks without seeing verdicts
    assert len(text.strip().splitlines()) >= 21
    assert ev.write_hand_check("v1", recs).read_text(encoding="utf-8-sig") == first
