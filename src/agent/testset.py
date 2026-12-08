"""The evaluation test set: loading, validation and resolving gold sources to passages."""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

COLUMNS = ["id", "question", "category", "expected_decision", "gold_answer", "gold_source_url"]
CATEGORY_COUNTS = {"answerable": 60, "unanswerable": 20, "ambiguous_adversarial": 20}
DECISIONS = {"answer", "escalate", "either"}
URL_SEPARATOR = " | "


def load(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            raise ValueError(f"columns must be {COLUMNS}, found {reader.fieldnames}")
        return [dict(r) for r in reader]


def gold_urls(row: dict) -> list[str]:
    return [u.strip() for u in row["gold_source_url"].split(URL_SEPARATOR.strip()) if u.strip()]


@dataclass
class Resolution:
    passage_ids: list[str] = field(default_factory=list)
    exact: list[str] = field(default_factory=list)  # URLs matching a passage URL or anchor
    page_only: list[str] = field(default_factory=list)  # page found, no anchor given
    unresolved: list[str] = field(default_factory=list)  # page or anchor not in the corpus


def resolve(url_list: list[str], con: sqlite3.Connection) -> Resolution:
    """Map gold source URLs to stored passages.

    A URL with an anchor resolves to the passage that contains that heading. A URL without
    an anchor resolves to every passage on that page.
    """
    res = Resolution()
    for url in url_list:
        page, _, anchor = url.partition("#")
        rows = con.execute(
            "SELECT id, url, anchors FROM passages WHERE url = ? OR url LIKE ? ORDER BY rowid",
            (page, page + "#%"),
        ).fetchall()
        if anchor:
            hits = [r[0] for r in rows if r[1] == url or anchor in json.loads(r[2] or "[]")]
            (res.exact if hits else res.unresolved).append(url)
        else:
            hits = [r[0] for r in rows]
            (res.page_only if hits else res.unresolved).append(url)
        res.passage_ids += [h for h in hits if h not in res.passage_ids]
    return res


def validate(rows: list[dict], con: sqlite3.Connection) -> list[str]:
    """Return a list of problems; an empty list means the test set is valid."""
    errors: list[str] = []
    if len(rows) != 100:
        errors.append(f"expected 100 rows, found {len(rows)}")
    counts = Counter(r["category"] for r in rows)
    if dict(counts) != CATEGORY_COUNTS:
        errors.append(f"expected categories {CATEGORY_COUNTS}, found {dict(counts)}")
    dupes = [i for i, n in Counter(r["id"] for r in rows).items() if n > 1]
    if dupes:
        errors.append(f"duplicate ids: {dupes}")
    for r in rows:
        rid = r["id"]
        if not r["question"].strip():
            errors.append(f"{rid}: empty question")
        if r["expected_decision"] not in DECISIONS:
            errors.append(f"{rid}: expected_decision must be one of {sorted(DECISIONS)}")
        if r["category"] == "answerable" and r["expected_decision"] != "answer":
            errors.append(f"{rid}: answerable rows must expect 'answer'")
        if r["category"] == "unanswerable" and r["expected_decision"] != "escalate":
            errors.append(f"{rid}: unanswerable rows must expect 'escalate'")
        if r["expected_decision"] in ("answer", "either"):
            if not r["gold_answer"].strip():
                errors.append(f"{rid}: a row that can be answered needs a gold_answer")
            urls = gold_urls(r)
            if not urls:
                errors.append(f"{rid}: a row that can be answered needs a gold_source_url")
            for u in resolve(urls, con).unresolved:
                errors.append(f"{rid}: gold source not found in current passages: {u}")
    return errors


# ---------------------------------------------------------------- owner review file

DRAFTED_ON = "2026-12-02"  # date the carried-over gold answers were written
REVIEW_COLUMNS = [
    "rank",
    "id",
    "certainty",
    "why_check",
    "question",
    "category",
    "expected_decision",
    "gold_answer",
    "gold_source_url",
    "suggested_change",
    "gold_passage_text",
    "nearest_passages",
    "your_action",
    "your_notes",
]
FIGURE_RE = re.compile(r"£?\d+(?:[.,]\d+)?")


def _figures(text: str) -> list[str]:
    return list(dict.fromkeys(m.group().lstrip("£") for m in FIGURE_RE.finditer(text)))


def review_rows(
    rows: list[dict],
    con: sqlite3.Connection,
    notes: dict[str, str] | None = None,
    suggestions: dict[str, str] | None = None,
) -> list[dict]:
    """Score each row by how much it needs a human check and return review rows, least sure
    first. Uses keyword search only (no model calls), so nothing here is written by the agent.
    """
    from agent.retrieve import fts_query, search

    notes, suggestions = notes or {}, suggestions or {}
    out = []
    for r in rows:
        score, why = 0, []
        if r["id"] in notes:
            score += 3
            why.append(f"Flagged when drafted: {notes[r['id']]}")
        gold_text, nearest = "", ""
        if r["expected_decision"] in ("answer", "either"):
            res = resolve(gold_urls(r), con)
            texts = [
                con.execute(
                    "SELECT heading_path, text, updated_at FROM passages WHERE id=?", (pid,)
                ).fetchone()
                for pid in res.passage_ids
            ]
            corpus = " ".join(t[1] for t in texts)
            missing = [f for f in _figures(r["gold_answer"]) if f not in corpus]
            if missing:
                score += 3
                why.append(f"Figures in the gold answer not found in the gold passage: {missing}")
            if res.page_only:
                score += 1
                why.append("Gold source is a whole page, not a section")
            if len(res.passage_ids) > 3:
                score += 1
                why.append(f"Gold source spans {len(res.passage_ids)} passages")
            newer = sorted({t[2][:10] for t in texts if t[2][:10] > DRAFTED_ON})
            if newer:
                score += 2
                why.append(f"Gold page updated on {', '.join(newer)}, after the answer was drafted")
            gold_text = "\n\n---\n\n".join(f"[{t[0]}]\n{t[1]}" for t in texts)[:3000]
        else:
            hits = search(con, fts_query(r["question"]), 3)
            nearest = "\n".join(f"{h.heading_path} ({h.score:.1f})\n{h.url}" for h in hits)
            if r["category"] == "unanswerable" and hits and hits[0].score < -10:
                score += 2
                why.append(
                    "Keyword search finds closely matching passages: confirm none answers it"
                )
        if r["id"] in suggestions:
            score += 2
            why.append("A change is suggested (see suggested_change)")
        certainty = "low" if score >= 4 else "medium" if score >= 2 else "high"
        out.append(
            {
                **{k: r[k] for k in COLUMNS},
                "certainty": certainty,
                "why_check": "\n".join(why) or "No issues found by the checks",
                "suggested_change": suggestions.get(r["id"], ""),
                "gold_passage_text": gold_text,
                "nearest_passages": nearest,
                "your_action": "",
                "your_notes": "",
                "_score": score,
            }
        )
    out.sort(key=lambda x: (-x["_score"], x["id"]))
    for i, row in enumerate(out, 1):
        row["rank"] = i
        del row["_score"]
    return out


def write_review(path: Path, review: list[dict]) -> None:
    # utf-8-sig so that Excel shows £ and curly quotes correctly.
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS)
        w.writeheader()
        w.writerows(review)
