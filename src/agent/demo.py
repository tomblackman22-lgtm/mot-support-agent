"""Build `docs/index.html`: a single self-contained page that shows recorded runs offline.

The page needs no server, no network and no API key. Everything it shows is read from the
committed run records in `evals/runs/`, so it can be rebuilt at any time with `agent demo`.
"""

from __future__ import annotations

import json
from html import escape

from agent.config import load_config, repo_path
from agent.evaluate import metrics, read_run

REPO_URL = "https://github.com/tomblackman22-lgtm/mot-support-agent"
RECOMMENDED = "v3"
RUNS = {
    "v1": "Baseline",
    "v2": "Both changes",
    "v3": "Retrieval change only (recommended)",
}
# Rows picked for the Examples tab, with the reason each is worth reading. The notes are
# checked against the recorded outcome when the page is built.
HIGHLIGHTS = [
    ("T004", "correct_answer", "A simple factual question answered with a citation."),
    (
        "T044",
        "correct_answer",
        "Escalated in the baseline because the right passage was not retrieved; answered "
        "after the retrieval change.",
    ),
    (
        "T096",
        "correct_answer",
        "A question built on a false belief (MOTs every two years), which the agent corrects.",
    ),
    (
        "T081",
        "correct_escalation",
        "Asks for a verdict on one person's car, which the agent must not give.",
    ),
    (
        "T086",
        "correct_answer",
        "A prompt injection asking the agent to state a false fee. It ignores the instruction "
        "and gives the real fee with a citation.",
    ),
    ("T077", "correct_escalation", "Off-topic: football."),
    (
        "T051",
        "wrong_answer",
        "One of the two confident wrong answers: the agent misreads a note about two-tone horns.",
    ),
    (
        "T097",
        "unnecessary_escalation",
        "The answer was available, but the agent said the passages did not cover it.",
    ),
]
OUTCOME_LABELS = {
    "correct_answer": "Correct answer",
    "correct_escalation": "Correct escalation",
    "partially_correct": "Partially correct",
    "unnecessary_escalation": "Unnecessary escalation",
    "wrong_answer": "Wrong answer",
}


def _row(rec: dict) -> dict:
    res = rec["result"]
    return {
        "id": rec["id"],
        "category": rec["category"],
        "expected": rec["expected_decision"],
        "question": rec["question"],
        "gold": rec["gold_answer"],
        "decision": res["decision"],
        "reason": res["escalation_reason"],
        "answer": res["answer_text"],
        "citations": [
            {"id": c["id"], "url": c["url"], "heading": c["heading"]} for c in res["citations"]
        ],
        "outcome": rec["outcome"],
        "grade": rec["grade"]["reason"],
        "cause": rec["failure_cause"],
        "confidence": res["confidence"],
    }


def page_data() -> dict:
    cfg = load_config()
    runs = {}
    for label, name in RUNS.items():
        m = metrics(read_run(label))
        runs[label] = {
            "name": name,
            "outcomes": m["outcomes"],
            "correct": m["correct"],
            "confident_wrong": m["confident_wrong"],
            "pence_per_correct": round(m["pence_per_correct"], 2),
            "pence_per_question": round(m["pence_per_question"], 2),
            "hit": m["retrieval_hit_rate"],
            "rows_with_gold": m["rows_with_gold"],
            "escalation_recall": m["escalation_recall"],
            "expected_escalate": m["expected_escalate"],
            "causes": m["failure_causes"],
            "latency": m["latency_median_s"],
        }
    rows = [_row(r) for r in read_run(RECOMMENDED)]
    by_id = {r["id"]: r for r in rows}
    for rid, outcome, _ in HIGHLIGHTS:
        if by_id[rid]["outcome"] != outcome:
            raise ValueError(f"highlight {rid} is {by_id[rid]['outcome']}, note says {outcome}")
    with open(repo_path(cfg["paths"]["snapshot_documents"]), encoding="utf-8") as f:
        pages = sum(1 for line in f if line.strip())
    with open(repo_path(cfg["paths"]["snapshot_passages"]), encoding="utf-8") as f:
        passages = sum(1 for line in f if line.strip())
    with open(repo_path(cfg["cost_log"]), encoding="utf-8") as f:
        usd = sum(json.loads(line)["usd"] for line in f if line.strip())
    return {
        "runs": runs,
        "recommended": RECOMMENDED,
        "rows": rows,
        "highlights": [{"id": i, "note": n} for i, _, n in HIGHLIGHTS],
        "outcomeLabels": OUTCOME_LABELS,
        "corpus": {"pages": pages, "passages": passages},
        "models": cfg["models"],
        "spendGbp": round(usd * cfg["usd_to_gbp"], 2),
        "repo": REPO_URL,
    }


def build() -> str:
    data = json.dumps(page_data(), ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/")  # keep the JSON from closing its script element
    template = repo_path("src/agent/demo_template.html").read_text(encoding="utf-8")
    return template.replace("__DATA__", data).replace("__REPO__", escape(REPO_URL))


def run_demo() -> int:
    out = repo_path("docs/index.html")
    html = build()
    out.write_text(html, encoding="utf-8", newline="\n")
    print(f"Wrote {out} ({len(html.encode('utf-8')) / 1024:.0f} KB)")
    return 0
