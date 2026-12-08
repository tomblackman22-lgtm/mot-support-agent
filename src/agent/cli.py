"""Command-line entry point: `agent <command>`."""

from __future__ import annotations

import argparse

from agent import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent",
        description="Answer UK MOT questions from GOV.UK guidance, or escalate to a person.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("ingest", help="Fetch GOV.UK guidance and update the passage snapshot.")
    sub.add_parser("verify-urls", help="Check that every passage URL and anchor resolves.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "ingest":
        from agent.ingest import run_ingest

        return run_ingest()
    if args.command == "verify-urls":
        from agent.ingest import run_verify_urls

        return run_verify_urls()
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
