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


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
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
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
