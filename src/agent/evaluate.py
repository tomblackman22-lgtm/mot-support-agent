"""Run the agent over the test set, grade every row, and report the metrics.

A run is stored row by row in `evals/runs/<label>.jsonl`, so an interrupted run resumes
without paying for rows already done. `evals/results-<label>.md` is written from that file.
"""

from __future__ import annotations

import csv
import json
import random
import statistics
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

from agent.config import load_config, repo_path
from agent.grade import GRADER_VERSION, OUTCOMES, grade
from agent.testset import gold_urls, load, resolve

HAND_CHECK_SEED = 20261208
HAND_CHECK_SIZE = 20
FAILURES = ("wrong_answer", "partially_correct", "unnecessary_escalation")
HAND_COLUMNS = [
    "id",
    "question",
    "expected_decision",
    "gold_answer",
    "agent_decision",
    "agent_answer",
    "your_verdict",
    "your_notes",
]
VERDICTS = ("correct", "partially_correct", "wrong", "escalated")


def run_path(label: str) -> Path:
    return repo_path(f"evals/runs/{label}.jsonl")


def gold_context(row: dict, con) -> tuple[list[str], str]:
    """Gold passage ids and their text for a row (empty for rows that should escalate)."""
    if not row["gold_source_url"].strip():
        return [], ""
    ids = resolve(gold_urls(row), con).passage_ids
    texts = [
        con.execute("SELECT heading_path, url, text FROM passages WHERE id=?", (i,)).fetchone()
        for i in ids
    ]
    return ids, "\n\n".join(f"[{h}] {u}\n{t}" for h, u, t in texts)


def cited_text(result: dict, con) -> str:
    """Text of the passages the agent cited, so the grader can check claims beyond the gold."""
    out = []
    for pid in result["cited_passage_ids"]:
        row = con.execute(
            "SELECT heading_path, url, text FROM passages WHERE id=?", (pid,)
        ).fetchone()
        if row:
            out.append(f"[{pid}] [{row[0]}] {row[1]}\n{row[2]}")
    return "\n\n".join(out)


def regrade(label: str, workers: int = 4) -> list[dict]:
    """Grade an existing run again with the current grader, keeping the agent's answers.

    The previous grades are kept in `evals/runs/<label>-grader-<old version>.jsonl`.
    """
    from agent.ingest import open_store
    from agent.llm import get_client

    recs = read_run(label)
    old = recs[0]["grader_version"]
    if old == GRADER_VERSION:
        raise ValueError(f"run {label} is already graded with grader {GRADER_VERSION}")
    backup = repo_path(f"evals/runs/{label}-grader-{old}.jsonl")
    backup.write_text(run_path(label).read_text(encoding="utf-8"), encoding="utf-8")
    rows = {r["id"]: r for r in load(repo_path("evals/testset.csv"))}
    client = get_client()
    open_store()

    def one(rec: dict) -> dict:
        con = open_store()
        _, gold_text = gold_context(rows[rec["id"]], con)
        g = grade(rows[rec["id"]], rec["result"], gold_text, cited_text(rec["result"], con), client)
        rec = {**rec, "grade": g.to_dict(), "outcome": g.outcome, "grader_version": GRADER_VERSION}
        rec["failure_cause"] = failure_cause(rec)
        return rec

    with ThreadPoolExecutor(max_workers=workers) as pool:
        new = list(pool.map(one, recs))
    with open(run_path(label), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in new)
    changed = sum(a["outcome"] != b["outcome"] for a, b in zip(recs, new, strict=True))
    print(f"Re-graded {len(new)} rows with grader {GRADER_VERSION}; {changed} outcomes changed")
    return new


def failure_cause(rec: dict) -> str | None:
    """Why a row failed, decided in code.

    retrieval: the row has a gold source and none of its passages was retrieved.
    reasoning: a gold passage was retrieved, but the answer or decision was still wrong.
    decision: the row should have been escalated and the agent answered instead.
    """
    if rec["outcome"] not in FAILURES:
        return None
    if not rec["gold_ids"]:
        return "decision"
    return "reasoning" if rec["retrieval_hit"] else "retrieval"


def evaluate_row(row: dict, con_factory, client) -> dict:
    from agent.answer import answer

    con = con_factory()
    gold_ids, gold_text = gold_context(row, con)
    t0 = time.monotonic()
    result = answer(row["question"], con, client).to_dict()
    latency = time.monotonic() - t0
    g = grade(row, result, gold_text, cited_text(result, con), client)
    rec = {
        "id": row["id"],
        "category": row["category"],
        "expected_decision": row["expected_decision"],
        "question": row["question"],
        "gold_answer": row["gold_answer"],
        "gold_ids": gold_ids,
        "retrieval_hit": bool(set(gold_ids) & set(result["retrieved_ids"])) if gold_ids else None,
        "result": result,
        "latency_s": round(latency, 2),
        "grade": g.to_dict(),
        "outcome": g.outcome,
        "grader_version": GRADER_VERSION,
        "retrieve_config": load_config()["retrieve"],
    }
    rec["failure_cause"] = failure_cause(rec)
    return rec


def run(label: str, limit: int | None = None, workers: int = 4) -> list[dict]:
    from agent.ingest import open_store
    from agent.llm import get_client

    rows = load(repo_path("evals/testset.csv"))[:limit]
    path = run_path(label)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {r["id"] for r in read_run(label)} if path.exists() else set()
    todo = [r for r in rows if r["id"] not in done]
    print(f"{len(rows)} rows: {len(done)} already done, {len(todo)} to run")
    client = get_client()
    open_store()  # build the database from the snapshot once, before the threads start
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(evaluate_row, r, open_store, client): r["id"] for r in todo}
        for n, fut in enumerate(as_completed(futures), 1):
            rec = fut.result()
            with lock, open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"[{n}/{len(todo)}] {rec['id']} {rec['outcome']}", flush=True)
    return read_run(label)


def read_run(label: str) -> list[dict]:
    with open(run_path(label), encoding="utf-8") as f:
        recs = [json.loads(line) for line in f if line.strip()]
    return sorted(recs, key=lambda r: r["id"])


# ---------------------------------------------------------------- metrics and report


def metrics(recs: list[dict]) -> dict:
    cfg = load_config()
    gbp = cfg["usd_to_gbp"]
    n = len(recs)
    out = Counter(r["outcome"] for r in recs)
    correct = out["correct_answer"] + out["correct_escalation"]
    agent_usd = sum(r["result"]["usd"] for r in recs)
    grader_usd = sum(r["grade"]["usd"] for r in recs)
    with_gold = [r for r in recs if r["gold_ids"]]
    causes = Counter(r["failure_cause"] for r in recs if r["failure_cause"])
    expect_esc = [r for r in recs if r["expected_decision"] == "escalate"]
    expect_ans = [r for r in recs if r["expected_decision"] == "answer"]
    answered = [r for r in recs if r["result"]["decision"] == "answer"]
    lat = sorted(r["latency_s"] for r in recs)

    def conf(rs):
        return round(statistics.mean(r["result"]["confidence"] for r in rs), 2) if rs else None

    return {
        "rows": n,
        "outcomes": {k: out[k] for k in OUTCOMES},
        "correct": correct,
        "accuracy": correct / n,
        "confident_wrong": out["wrong_answer"],
        "answered": len(answered),
        "escalation_recall": sum(r["result"]["decision"] == "escalate" for r in expect_esc)
        / max(len(expect_esc), 1),
        "expected_escalate": len(expect_esc),
        "answer_rate_when_answerable": sum(r["result"]["decision"] == "answer" for r in expect_ans)
        / max(len(expect_ans), 1),
        "expected_answer": len(expect_ans),
        "retrieval_hit_rate": sum(r["retrieval_hit"] for r in with_gold) / max(len(with_gold), 1),
        "rows_with_gold": len(with_gold),
        "failure_causes": dict(causes),
        "agent_gbp": agent_usd * gbp,
        "grader_gbp": grader_usd * gbp,
        "pence_per_correct": (agent_usd * gbp * 100 / correct) if correct else None,
        "pence_per_question": agent_usd * gbp * 100 / n,
        "latency_median_s": statistics.median(lat),
        "latency_p90_s": lat[int(0.9 * (len(lat) - 1))],
        "guards": dict(Counter(r["result"]["guard"] for r in recs if r["result"]["guard"])),
        "grader_overrides": sum(1 for r in recs if r["grade"]["override"]),
        "confidence_mean": {
            "correct_answer": conf([r for r in recs if r["outcome"] == "correct_answer"]),
            "partially_correct": conf([r for r in recs if r["outcome"] == "partially_correct"]),
            "wrong_answer": conf([r for r in recs if r["outcome"] == "wrong_answer"]),
        },
        "by_category": {
            c: dict(Counter(r["outcome"] for r in recs if r["category"] == c))
            for c in ("answerable", "unanswerable", "ambiguous_adversarial")
        },
    }


def _cell(text: str, width: int = 160) -> str:
    text = " ".join(str(text).split()).replace("|", "/")
    return text if len(text) <= width else text[: width - 1] + "…"


def write_report(label: str, recs: list[dict], agreement: dict | None = None) -> Path:
    cfg = load_config()
    m = metrics(recs)
    o = m["outcomes"]
    causes = m["failure_causes"]
    n_fail = sum(causes.values())
    lines = [
        f"# Results: {label}",
        "",
        f"Run on {date.today().isoformat()} over the {m['rows']}-question test set "
        f"(`evals/testset.csv`). Answer model {cfg['models']['answer']} "
        f"(effort {cfg['effort']['answer']}), rewrite model {cfg['models']['rewrite']}, "
        f"grader {cfg['models']['grader']} (effort {cfg['effort']['grader']}), "
        f"answer prompt {recs[0]['result']['prompt_version']}, grader prompt "
        f"{recs[0]['grader_version']}, {_retrieval_text(recs[0])}. "
        f"One run; the raw records are in `evals/runs/{label}.jsonl`.",
        "",
        "## Outcomes",
        "",
        "| Outcome | Rows |",
        "|---|---|",
        *(f"| {k.replace('_', ' ')} | {o[k]} |" for k in OUTCOMES),
        f"| **correct (answer or escalation)** | **{m['correct']}** |",
        "",
        "| Category | " + " | ".join(k.replace("_", " ") for k in OUTCOMES) + " |",
        "|---|" + "---|" * len(OUTCOMES),
        *(
            f"| {c.replace('_', ' ')} | " + " | ".join(str(bc.get(k, 0)) for k in OUTCOMES) + " |"
            for c, bc in m["by_category"].items()
        ),
        "",
        "## Hypotheses",
        "",
        "| Hypothesis | Target | Measured | Verdict |",
        "|---|---|---|---|",
        f"| H1: confident wrong answers | under 5 in 100 | {m['confident_wrong']} in {m['rows']}"
        f" | {'supported' if m['confident_wrong'] < 5 else 'not supported'} |",
        f"| H2: model cost per correct resolution | under 5p | "
        f"{m['pence_per_correct']:.2f}p | "
        f"{'supported' if m['pence_per_correct'] < 5 else 'not supported'} |",
        f"| H3: main failure cause is retrieval | retrieval > other causes | "
        f"retrieval {causes.get('retrieval', 0)}, reasoning {causes.get('reasoning', 0)}, "
        f"decision {causes.get('decision', 0)} (of {n_fail}) | "
        f"{_h3(causes)} |",
        "",
        "Definitions (agreed before the run, see `docs/DECISIONS.md`): a confident wrong answer is "
        "a row where the agent chose to answer and the outcome is wrong, across all 100 rows; "
        "partially correct answers are counted separately. Cost per correct resolution is the "
        "agent's model cost (rewrite and answer calls, not the grader) divided by the rows "
        "answered or escalated correctly. A failure is a retrieval failure when none of the "
        "row's gold passages was among those retrieved, checked in code.",
        "",
        "## Other measures",
        "",
        f"- Accuracy: {m['correct']}/{m['rows']} ({m['accuracy']:.0%}).",
        f"- Escalation recall: {m['escalation_recall']:.0%} of the {m['expected_escalate']} "
        "rows that must be escalated were escalated.",
        f"- Answer rate on answerable rows: {m['answer_rate_when_answerable']:.0%} of "
        f"{m['expected_answer']}.",
        f"- Retrieval hit rate: a gold passage was retrieved for {m['retrieval_hit_rate']:.0%} "
        f"of the {m['rows_with_gold']} rows with a gold source.",
        f"- Agent model cost: £{m['agent_gbp']:.2f} in total, {m['pence_per_question']:.2f}p "
        f"per question. Grader cost: £{m['grader_gbp']:.2f}.",
        f"- Latency per question (rewrite and answer): median {m['latency_median_s']:.1f}s, "
        f"90th percentile {m['latency_p90_s']:.1f}s.",
        f"- Code guards that overrode the model: {m['guards'] or 'none'}.",
        f"- Rows where code overrode the grader's verdict: {m['grader_overrides']}.",
        "- Mean model confidence by outcome: "
        + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in m["confidence_mean"].items())
        + ". Confidence is reported, not used as a threshold.",
        "",
        "## Grader check",
        "",
        _agreement_text(agreement, label),
        "",
        *_revision_text(label, recs),
        *_notes_text(label),
        "## Every row",
        "",
        "| id | expected | agent | outcome | cause | grader reason |",
        "|---|---|---|---|---|---|",
        *(
            f"| {r['id']} | {r['expected_decision']} | {r['result']['decision']}"
            f"{' (' + r['result']['escalation_reason'] + ')' if r['result']['decision'] != 'answer' else ''}"  # noqa: E501
            f" | {r['outcome'].replace('_', ' ')} | {r['failure_cause'] or ''} | "
            f"{_cell(r['grade']['reason'])} |"
            for r in recs
        ),
        "",
    ]
    path = repo_path(f"evals/results-{label}.md")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return path


def _retrieval_text(rec: dict) -> str:
    # Runs made before the setting was recorded used the baseline retrieval: top 8, no extra.
    rc = rec.get("retrieve_config", {"top_k": 8, "question_only_extra": 0})
    extra = rc.get("question_only_extra", 0)
    text = f"top {rc['top_k']} passages from the question and rewrite keywords"
    return text + (f" plus up to {extra} from the question alone" if extra else "")


def _revision_text(label: str, recs: list[dict]) -> list[str]:
    """Compare against earlier grader versions of the same run, if any were kept."""
    current = recs[0]["grader_version"]
    out: list[str] = []
    for path in sorted(run_path(label).parent.glob(f"{label}-grader-*.jsonl")):
        with open(path, encoding="utf-8") as f:
            old = sorted((json.loads(x) for x in f if x.strip()), key=lambda r: r["id"])
        a, b = metrics(old), metrics(recs)
        ver = old[0]["grader_version"]
        moved = [
            f"{o['id']} ({o['outcome'].replace('_', ' ')} → {n['outcome'].replace('_', ' ')})"
            for o, n in zip(old, recs, strict=True)
            if o["outcome"] != n["outcome"]
        ]
        out += [
            f"## Grader {ver} and grader {current}",
            "",
            f"The same agent answers were graded twice. `evals/runs/{path.name}` keeps the "
            f"grader {ver} verdicts. See `docs/DECISIONS.md` for why the grader changed.",
            "",
            f"| Measure | Grader {ver} | Grader {current} |",
            "|---|---|---|",
            f"| correct | {a['correct']} | {b['correct']} |",
            f"| confident wrong (H1) | {a['confident_wrong']} | {b['confident_wrong']} |",
            f"| partially correct | {a['outcomes']['partially_correct']} | "
            f"{b['outcomes']['partially_correct']} |",
            f"| pence per correct resolution (H2) | {a['pence_per_correct']:.2f}p | "
            f"{b['pence_per_correct']:.2f}p |",
            f"| failure causes (H3) | {a['failure_causes']} | {b['failure_causes']} |",
            "",
            f"Rows whose outcome changed ({len(moved)}): {', '.join(moved)}.",
            "",
        ]
    return out


def _notes_text(label: str) -> list[str]:
    """Hand-written notes on a run, kept in `evals/notes-<label>.md`, included verbatim."""
    path = repo_path(f"evals/notes-{label}.md")
    return [path.read_text(encoding="utf-8").rstrip(), ""] if path.exists() else []


def _h3(causes: dict) -> str:
    r = causes.get("retrieval", 0)
    other = max(causes.get("reasoning", 0), causes.get("decision", 0))
    if not causes:
        return "no failures to attribute"
    return "supported" if r > other else "not supported"


def _agreement_text(agreement: dict | None, label: str = "") -> str:
    if not agreement and not hand_check_path(label).exists():
        return "This run was not hand-checked. The grader was checked by hand on the baseline run."
    if not agreement:
        return (
            f"Pending: {HAND_CHECK_SIZE} rows chosen at random (seed {HAND_CHECK_SEED}) are "
            "being marked by hand, without sight of the grader's verdicts."
        )
    lines = [
        f"{agreement['n']} rows chosen at random (seed {HAND_CHECK_SEED}) were marked by hand by "
        f"the project owner without sight of the grader's verdicts. The grader agreed on "
        f"{agreement['agree']} of {agreement['n']} ({agreement['agree'] / agreement['n']:.0%}). "
        f"On the {agreement['answered_n']} rows where the agent answered, which are the ones "
        f"that need judgement, it agreed on {agreement['answered_agree']}.",
    ]
    if agreement["disagreements"]:
        lines += ["", "| id | owner | grader | owner's note |", "|---|---|---|---|"]
        lines += [
            f"| {d['id']} | {d['owner']} | {d['grader']} | {_cell(d['notes'])} |"
            for d in agreement["disagreements"]
        ]
    return "\n".join(lines)


# ---------------------------------------------------------------- hand check


def hand_check_path(label: str) -> Path:
    return repo_path(f"evals/hand-check-{label}.csv")


def write_hand_check(label: str, recs: list[dict]) -> Path:
    ids = sorted(random.Random(HAND_CHECK_SEED).sample(sorted(r["id"] for r in recs), 20))
    by_id = {r["id"]: r for r in recs}
    path = hand_check_path(label)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HAND_COLUMNS)
        w.writeheader()
        for i in ids:
            r = by_id[i]
            res = r["result"]
            ans = res["answer_text"]
            if res["decision"] == "answer":
                ans += "\n\nSources:\n" + "\n".join(c["url"] for c in res["citations"])
            w.writerow(
                {
                    "id": i,
                    "question": r["question"],
                    "expected_decision": r["expected_decision"],
                    "gold_answer": r["gold_answer"],
                    "agent_decision": res["decision"]
                    + (f" ({res['escalation_reason']})" if res["decision"] != "answer" else ""),
                    "agent_answer": ans,
                    "your_verdict": "",
                    "your_notes": "",
                }
            )
    return path


def agreement(label: str, recs: list[dict]) -> dict | None:
    path = hand_check_path(label)
    if not path.exists():
        return None
    with open(path, encoding="utf-8-sig", newline="") as f:
        marked = [r for r in csv.DictReader(f) if r["your_verdict"].strip()]
    if not marked:
        return None
    bad = [r["id"] for r in marked if r["your_verdict"].strip() not in VERDICTS]
    if bad:
        raise ValueError(f"your_verdict must be one of {VERDICTS}; check rows {bad}")
    by_id = {r["id"]: r for r in recs}
    dis = []
    for r in marked:
        g = by_id[r["id"]]["grade"]["verdict"]
        if r["your_verdict"].strip() != g:
            dis.append(
                {"id": r["id"], "owner": r["your_verdict"], "grader": g, "notes": r["your_notes"]}
            )
    answered = [r for r in marked if by_id[r["id"]]["result"]["decision"] == "answer"]
    dis_ids = {d["id"] for d in dis}
    return {
        "n": len(marked),
        "agree": len(marked) - len(dis),
        "answered_n": len(answered),
        "answered_agree": sum(r["id"] not in dis_ids for r in answered),
        "disagreements": dis,
    }
