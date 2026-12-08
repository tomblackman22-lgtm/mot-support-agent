"""Command-line entry point: `agent <command>`."""

from __future__ import annotations

import argparse
import json
import sys

from agent import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent",
        description="Answer UK MOT questions from GOV.UK guidance, or escalate to a person.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")
    ing = sub.add_parser("ingest", help="Fetch GOV.UK guidance and update the passage snapshot.")
    ing.add_argument(
        "--force", action="store_true", help="Ignore stored ETags and re-chunk every page."
    )
    sub.add_parser("verify-urls", help="Check that every passage URL and anchor resolves.")
    s = sub.add_parser("search", help="Show the passages retrieved for a question.")
    s.add_argument("question")
    s.add_argument(
        "--rewrite",
        action="store_true",
        help="Also run the model query-rewrite step (needs an API key).",
    )
    a = sub.add_parser("ask", help="Answer a question, or escalate it (needs an API key).")
    a.add_argument("question")
    a.add_argument("--no-rewrite", action="store_true", help="Skip the query-rewrite step.")
    a.add_argument("--json", action="store_true", help="Print the full result as JSON.")
    t = sub.add_parser("testset", help="Validate the test set or build the owner review file.")
    t.add_argument("action", choices=["check", "review"])
    t.add_argument("--notes", help="JSON file of per-row notes to show in the review file.")
    t.add_argument("--suggestions", help="JSON file of per-row suggested changes.")
    e = sub.add_parser("eval", help="Run and grade the test set, or rebuild the report.")
    e.add_argument("action", choices=["run", "regrade", "report"])
    e.add_argument("--label", default="v1", help="Run name, used in the output file names.")
    e.add_argument("--limit", type=int, help="Only the first N rows (for a dry run).")
    e.add_argument("--workers", type=int, default=4, help="Rows run in parallel.")
    e.add_argument(
        "--hand-check", action="store_true", help="Also write the 20-row blind hand-check file."
    )
    sub.add_parser("demo", help="Build docs/index.html from the recorded runs (offline).")
    return parser


def cmd_search(question: str, rewrite: bool) -> int:
    from agent.ingest import open_store
    from agent.retrieve import retrieve

    r = retrieve(question, open_store(), use_rewrite=rewrite)
    print(f"Question: {question}")
    if r.rewrite_used:
        print(f"Rewrite keywords: {', '.join(r.keywords)} (cost ${r.rewrite_usd:.5f})")
    else:
        print("Rewrite: not used (keyword search only, no API call)")
    print(f"FTS query: {r.fts_query}\n")
    for i, p in enumerate(r.passages, 1):
        print(f"{i}. [{p.id}] {p.heading_path}")
        print(f"   {p.url}  (updated {p.updated_at[:10]}, BM25 {p.score:.2f})")
    if not r.passages:
        print("No passages matched.")
    return 0


def cmd_ask(question: str, use_rewrite: bool, as_json: bool) -> int:
    from agent.answer import answer
    from agent.ingest import open_store

    r = answer(question, open_store(), use_rewrite=use_rewrite)
    if as_json:
        print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))
        return 0
    print(f"Question: {r.question}")
    print(
        f"Decision: {r.decision}" + (f" ({r.escalation_reason})" if r.decision != "answer" else "")
    )
    print(f"Answer: {r.answer_text}")
    for c in r.citations:
        print(f"  [{c['id']}] {c['heading']}\n      {c['url']}")
    print(f"Confidence: {r.confidence:.2f}" + (f" | Guard: {r.guard}" if r.guard else ""))
    print(f"Retrieved: {', '.join(r.retrieved_ids)}")
    print(
        f"Model: {r.model}, prompt {r.prompt_version} | answer tokens in {r.input_tokens}, "
        f"out {r.output_tokens} | cost ${r.usd:.5f}"
    )
    return 0


def cmd_testset(action: str, notes: str | None, suggestions: str | None) -> int:
    from pathlib import Path

    from agent.config import repo_path
    from agent.ingest import open_store
    from agent.testset import load, review_rows, validate, write_review

    con = open_store()
    rows = load(repo_path("evals/testset.csv"))
    errors = validate(rows, con)
    print(f"{len(rows)} rows; {len(errors)} problems")
    for e in errors:
        print(f"  {e}")
    if action == "review":

        def read(p):
            return json.loads(Path(p).read_text(encoding="utf-8")) if p else None

        review = review_rows(rows, con, read(notes), read(suggestions))
        out = repo_path("evals/review.csv")
        write_review(out, review)
        counts = {c: sum(r["certainty"] == c for r in review) for c in ("low", "medium", "high")}
        print(f"Review file written to evals/review.csv: {counts}")
    return 1 if errors else 0


def cmd_eval(action: str, label: str, limit: int | None, workers: int, hand: bool) -> int:
    from agent import evaluate as ev

    if action == "run":
        recs = ev.run(label, limit, workers)
    elif action == "regrade":
        recs = ev.regrade(label, workers)
    else:
        recs = ev.read_run(label)
    if hand and len(recs) == 100 and not ev.hand_check_path(label).exists():
        print(f"Hand-check file written to {ev.write_hand_check(label, recs)}")
    path = ev.write_report(label, recs, ev.agreement(label, recs))
    m = ev.metrics(recs)
    print(f"Report written to {path}")
    print(
        f"correct {m['correct']}/{m['rows']} | confident wrong {m['confident_wrong']} | "
        f"{m['pence_per_correct'] or 0:.2f}p per correct | failure causes {m['failure_causes']}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    from agent.llm import MissingApiKey

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run_command(parser, args)
    except MissingApiKey as e:
        print(f"{e} `agent search` works without one.", file=sys.stderr)
        return 2


def run_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    if args.command == "ingest":
        from agent.ingest import run_ingest

        return run_ingest(force=args.force)
    if args.command == "verify-urls":
        from agent.ingest import run_verify_urls

        return run_verify_urls()
    if args.command == "search":
        return cmd_search(args.question, args.rewrite)
    if args.command == "ask":
        return cmd_ask(args.question, not args.no_rewrite, args.json)
    if args.command == "testset":
        return cmd_testset(args.action, args.notes, args.suggestions)
    if args.command == "demo":
        from agent.demo import run_demo

        return run_demo()
    if args.command == "eval":
        return cmd_eval(args.action, args.label, args.limit, args.workers, args.hand_check)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
