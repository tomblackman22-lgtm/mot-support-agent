"""Ingest GOV.UK MOT guidance through the Content API into SQLite with an FTS5 index.

Pipeline: sources.yaml -> Content API (1-second delay, child sections one level down)
-> HTML split on headings -> passages of at most 400 words -> SQLite -> JSONL snapshot.

Change detection: every fetched path stores its ETag. A re-run sends If-None-Match and
GOV.UK answers 304 with an empty body for unchanged pages, which are then left as they are.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml
from bs4 import BeautifulSoup, NavigableString, Tag

from agent.config import load_config, repo_path

API = "https://www.gov.uk/api/content"
WEB = "https://www.gov.uk"
ATTRIBUTION = "Contains public sector information licensed under the Open Government Licence v3.0."
HEADINGS = {"h2": 2, "h3": 3, "h4": 4, "h5": 5}
BLOCKS = {"p", "ul", "ol", "table", "pre", "blockquote", "dl"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    api_path TEXT PRIMARY KEY,
    title TEXT, url TEXT, doc_type TEXT, audience TEXT, parent TEXT,
    updated_at TEXT, etag TEXT, children TEXT, fetched_at TEXT, status TEXT, error TEXT,
    n_passages INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS passages (
    rowid INTEGER PRIMARY KEY,
    id TEXT UNIQUE,
    api_path TEXT, title TEXT, heading_path TEXT, url TEXT, updated_at TEXT,
    audience TEXT, text TEXT, word_count INTEGER, anchors TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
    text, title, heading_path, content='passages', content_rowid='rowid',
    tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS passages_ai AFTER INSERT ON passages BEGIN
  INSERT INTO passages_fts(rowid, text, title, heading_path)
  VALUES (new.rowid, new.text, new.title, new.heading_path);
END;
CREATE TRIGGER IF NOT EXISTS passages_ad AFTER DELETE ON passages BEGIN
  INSERT INTO passages_fts(passages_fts, rowid, text, title, heading_path)
  VALUES ('delete', old.rowid, old.text, old.title, old.heading_path);
END;
"""

PASSAGE_FIELDS = (
    "id",
    "api_path",
    "title",
    "heading_path",
    "url",
    "updated_at",
    "audience",
    "text",
    "word_count",
    "anchors",
)
DOCUMENT_FIELDS = (
    "api_path",
    "title",
    "url",
    "doc_type",
    "audience",
    "parent",
    "updated_at",
    "etag",
    "children",
    "n_passages",
)


# ---------------------------------------------------------------- HTML -> sections


@dataclass
class Section:
    headings: list[str]  # heading path within the page, outermost first
    anchor: str | None
    blocks: list[str] = field(default_factory=list)


def _text(el: Tag) -> str:
    return " ".join(el.get_text(" ", strip=True).split())


def _block_text(el: Tag) -> str:
    if el.name in ("ul", "ol"):
        items = [_text(li) for li in el.find_all("li", recursive=False)]
        return "\n".join(f"- {i}" for i in items if i)
    if el.name == "table":
        rows = []
        for tr in el.find_all("tr"):
            cells = [_text(c) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(" | ".join(cells))
        return "\n".join(rows)
    return _text(el)


def _walk(node: Tag) -> Iterator[tuple[str, Tag]]:
    for child in node.children:
        if isinstance(child, NavigableString) or not isinstance(child, Tag):
            continue
        if child.name in HEADINGS:
            yield "h", child
        elif child.name in BLOCKS:
            yield "b", child
        else:  # div, section, details and other wrappers
            yield from _walk(child)


def html_to_sections(html: str) -> list[Section]:
    soup = BeautifulSoup(html or "", "html.parser")
    sections = [Section(headings=[], anchor=None)]
    stack: list[tuple[int, str]] = []
    for kind, el in _walk(soup):
        if kind == "h":
            title = _text(el)
            if not title or title.lower() == "in this section":
                continue
            level = HEADINGS[el.name]
            stack = [(lv, t) for lv, t in stack if lv < level] + [(level, title)]
            sections.append(Section([t for _, t in stack], el.get("id")))
        else:
            txt = _block_text(el)
            if txt:
                sections[-1].blocks.append(txt)
    return [s for s in sections if s.blocks]


# ---------------------------------------------------------------- sections -> passages


@dataclass
class Chunk:
    headings: list[str]
    anchor: str | None  # where the passage's URL points: the first heading it contains
    text: str
    anchors: list[str] = field(default_factory=list)  # every heading id inside the passage

    @property
    def words(self) -> int:
        return len(self.text.split())


def _split_block(block: str, max_words: int) -> list[str]:
    """Split one oversize block on line boundaries (table rows, list items), then on words."""
    out: list[str] = []
    cur: list[str] = []
    for line in block.split("\n"):
        if cur and len(" ".join([*cur, line]).split()) > max_words:
            out.append("\n".join(cur))
            cur = []
        cur.append(line)
    if cur:
        out.append("\n".join(cur))
    final: list[str] = []
    for part in out:
        words = part.split()
        if len(words) <= max_words:
            final.append(part)
        else:
            final += [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]
    return final


def _merge(prev: Chunk, nxt: Chunk) -> Chunk:
    """Join two pieces of one page, keeping the later piece's heading as a line in the text."""
    sub = f"{nxt.headings[-1]}\n" if nxt.headings and nxt.headings != prev.headings else ""
    common: list[str] = []
    for x, y in zip(prev.headings, nxt.headings, strict=False):
        if x != y:
            break
        common.append(x)
    anchors = prev.anchors + [a for a in nxt.anchors if a not in prev.anchors]
    return Chunk(common, prev.anchor, f"{prev.text}\n\n{sub}{nxt.text}", anchors)


def sections_to_chunks(sections: list[Section], min_words: int, max_words: int) -> list[Chunk]:
    """Pack sections into passages on heading boundaries.

    1. Each section becomes one or more pieces of at most max_words, split at block,
       then line, then word boundaries.
    2. While a passage is under min_words, the next piece of the same page is merged into
       it if the result stays within max_words. The later piece's heading is kept as a line
       of text, and the passage's heading path becomes the headings both pieces share.
       Pages are chunked separately, so text never crosses a page boundary, and a passage
       is shorter than min_words only when the rest of its page could not be added.
    """
    pieces: list[Chunk] = []
    for s in sections:
        ids = [s.anchor] if s.anchor else []
        cur: list[str] = []
        for block in s.blocks:
            parts = _split_block(block, max_words) if len(block.split()) > max_words else [block]
            for b in parts:
                if cur and len(" ".join([*cur, b]).split()) > max_words:
                    pieces.append(Chunk(list(s.headings), s.anchor, "\n".join(cur), ids))
                    cur = []
                cur.append(b)
        if cur:
            pieces.append(Chunk(list(s.headings), s.anchor, "\n".join(cur), ids))

    chunks: list[Chunk] = []
    for p in pieces:
        prev = chunks[-1] if chunks else None
        if prev and prev.words < min_words and _merge(prev, p).words <= max_words:
            chunks[-1] = _merge(prev, p)
        else:
            chunks.append(p)

    # A small trailing piece joins its predecessor if that stays within max_words.
    if len(chunks) > 1:
        prev, last = chunks[-2], chunks[-1]
        if last.words < min_words // 2 and _merge(prev, last).words <= max_words:
            chunks[-2:] = [_merge(prev, last)]
    return chunks


# ---------------------------------------------------------------- fetching


@dataclass
class FetchResult:
    status: int
    etag: str | None
    data: dict | None


Fetcher = Callable[[str, str | None], FetchResult]


def http_fetcher(user_agent: str, delay_s: float) -> Fetcher:
    """Content API fetcher with a fixed delay between requests and conditional GETs."""
    client = httpx.Client(timeout=30, headers={"User-Agent": user_agent}, follow_redirects=True)
    last = [0.0]

    def fetch(api_path: str, etag: str | None) -> FetchResult:
        wait = delay_s - (time.monotonic() - last[0])
        if wait > 0:
            time.sleep(wait)
        headers = {"If-None-Match": etag} if etag else {}
        r = client.get(f"{API}{api_path}", headers=headers)
        last[0] = time.monotonic()
        if r.status_code == 304:
            return FetchResult(304, etag, None)
        if r.status_code != 200:
            return FetchResult(r.status_code, None, None)
        return FetchResult(200, r.headers.get("etag"), r.json())

    return fetch


# ---------------------------------------------------------------- store


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def passage_id(page_url: str, index: int) -> str:
    """Stable id for the index-th passage of a page. Unchanged pages keep their ids."""
    return hashlib.sha1(f"{page_url}|{index}".encode()).hexdigest()[:10]


def _govspeak(v: Any) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        for item in v:
            if item.get("content_type") == "text/html":
                return item["content"]
    return ""


def pages_from_doc(d: dict, root_title: str = "") -> list[tuple[str, str, str, str]]:
    """Return (page_url, page_title, html, root_title) for each page in a content item.

    Guides carry their parts inline; other formats have a single body.
    """
    det = d.get("details", {}) or {}
    base = d["base_path"]
    if det.get("parts"):
        return [
            (f"{WEB}{base}/{p['slug']}", p["title"], p.get("body", ""), d["title"])
            for p in det["parts"]
        ]
    html = _govspeak(det.get("body"))
    if not html and det.get("introductory_paragraph"):
        html = _govspeak(det["introductory_paragraph"]) + _govspeak(det.get("more_information"))
    return [(f"{WEB}{base}", d["title"], html, root_title)]


def child_paths(d: dict) -> list[str]:
    det = d.get("details", {}) or {}
    return [
        s["base_path"]
        for g in det.get("child_section_groups", []) or []
        for s in g.get("child_sections", [])
    ]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def store_doc(
    con: sqlite3.Connection,
    api_path: str,
    d: dict,
    audience: str,
    parent: str | None,
    etag: str | None,
    cfg: dict,
) -> int:
    con.execute("DELETE FROM passages WHERE api_path=?", (api_path,))
    updated = d.get("public_updated_at") or d.get("updated_at")
    root_title = ""
    if parent:
        row = con.execute("SELECT title FROM documents WHERE api_path=?", (parent,)).fetchone()
        root_title = (row["title"] if row else "") or ""
    n = 0
    for page_url, page_title, html, root in pages_from_doc(d, root_title):
        chunks = sections_to_chunks(
            html_to_sections(html), cfg["ingest"]["min_words"], cfg["ingest"]["max_words"]
        )
        for i, c in enumerate(chunks):
            heading_path = " > ".join(h for h in [root, page_title, *c.headings] if h)
            url = f"{page_url}#{c.anchor}" if c.anchor else page_url
            con.execute(
                "INSERT INTO passages(id, api_path, title, heading_path, url, updated_at,"
                " audience, text, word_count, anchors) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    passage_id(page_url, i),
                    api_path,
                    page_title,
                    heading_path,
                    url,
                    updated,
                    audience,
                    c.text,
                    c.words,
                    json.dumps(c.anchors),
                ),
            )
            n += 1
    con.execute(
        "INSERT OR REPLACE INTO documents(api_path, title, url, doc_type, audience, parent,"
        " updated_at, etag, children, fetched_at, status, error, n_passages)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            api_path,
            d.get("title"),
            f"{WEB}{d['base_path']}",
            d.get("document_type"),
            audience,
            parent,
            updated,
            etag,
            json.dumps(child_paths(d)),
            _now(),
            "ok",
            None,
            n,
        ),
    )
    return n


def _mark(con, api_path: str, audience: str, parent: str | None, status: str, error=None):
    con.execute(
        "INSERT INTO documents(api_path, audience, parent, status, error, fetched_at)"
        " VALUES (?,?,?,?,?,?)"
        " ON CONFLICT(api_path) DO UPDATE SET status=excluded.status, error=excluded.error,"
        " fetched_at=excluded.fetched_at",
        (api_path, audience, parent, status, error, _now()),
    )


def ingest(
    sources: list[dict], con: sqlite3.Connection, fetch: Fetcher, cfg: dict, force: bool = False
) -> dict:
    """Fetch every source (and its children where asked) and update the store.

    Pages that are no longer listed by sources.yaml or by their parent manual are removed.
    force=True ignores stored ETags, so every page is fetched and re-chunked.
    """
    stats = {"fetched": 0, "unchanged": 0, "failed": 0, "removed": 0, "passages_written": 0}
    seen: set[str] = set()

    def one(api_path: str, audience: str, parent: str | None) -> list[str] | None:
        """Fetch one path. Returns its child paths, or None if it failed."""
        seen.add(api_path)
        row = con.execute(
            "SELECT etag, children FROM documents WHERE api_path=? AND status != 'failed'",
            (api_path,),
        ).fetchone()
        try:
            r = fetch(api_path, row["etag"] if row and not force else None)
        except httpx.HTTPError as e:
            _mark(con, api_path, audience, parent, "failed", repr(e)[:200])
            stats["failed"] += 1
            return None
        if r.status == 304 and row:
            stats["unchanged"] += 1
            _mark(con, api_path, audience, parent, "unchanged")
            return json.loads(row["children"] or "[]")
        if r.status != 200 or r.data is None:
            _mark(con, api_path, audience, parent, "failed", f"HTTP {r.status}")
            stats["failed"] += 1
            return None
        stats["fetched"] += 1
        stats["passages_written"] += store_doc(con, api_path, r.data, audience, parent, r.etag, cfg)
        return child_paths(r.data)

    for src in sources:
        path, audience = src["path"], src.get("audience", "motorist")
        kids = one(path, audience, None)
        con.commit()
        if kids is None or not src.get("follow_children"):
            continue
        excluded = set(src.get("exclude_children", []))
        for child in kids:
            if child not in excluded:
                one(child, audience, path)
                con.commit()

    stale = [
        r["api_path"]
        for r in con.execute("SELECT api_path FROM documents").fetchall()
        if r["api_path"] not in seen
    ]
    for api_path in stale:
        con.execute("DELETE FROM passages WHERE api_path=?", (api_path,))
        con.execute("DELETE FROM documents WHERE api_path=?", (api_path,))
    stats["removed"] = len(stale)
    con.commit()
    return stats


# ---------------------------------------------------------------- snapshot


def export_snapshot(con: sqlite3.Connection, passages_path: Path, documents_path: Path) -> None:
    """Write the store to JSONL, one record per line, in a stable order for clean diffs."""
    passages = con.execute(
        f"SELECT {', '.join(PASSAGE_FIELDS)} FROM passages ORDER BY api_path, rowid"
    ).fetchall()
    documents = con.execute(
        f"SELECT {', '.join(DOCUMENT_FIELDS)} FROM documents"
        " WHERE status != 'failed' ORDER BY api_path"
    ).fetchall()
    for path, rows in ((passages_path, passages), (documents_path, documents)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")


def load_snapshot(con: sqlite3.Connection, passages_path: Path, documents_path: Path) -> int:
    """Rebuild an empty store from the committed snapshot. Returns the passage count."""
    with open(documents_path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            con.execute(
                f"INSERT INTO documents({', '.join(DOCUMENT_FIELDS)}, status, fetched_at)"
                f" VALUES ({', '.join('?' * len(DOCUMENT_FIELDS))}, 'snapshot', NULL)",
                [d.get(k) for k in DOCUMENT_FIELDS],
            )
    n = 0
    with open(passages_path, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            con.execute(
                f"INSERT INTO passages({', '.join(PASSAGE_FIELDS)})"
                f" VALUES ({', '.join('?' * len(PASSAGE_FIELDS))})",
                [p.get(k) for k in PASSAGE_FIELDS],
            )
            n += 1
    con.commit()
    return n


def open_store(cfg: dict | None = None) -> sqlite3.Connection:
    """Open the local store, building it from the committed snapshot if it does not exist."""
    cfg = cfg or load_config()
    db_path = repo_path(cfg["paths"]["db"])
    passages_path = repo_path(cfg["paths"]["snapshot_passages"])
    documents_path = repo_path(cfg["paths"]["snapshot_documents"])
    fresh = not db_path.exists()
    con = connect(db_path)
    if fresh and passages_path.exists() and documents_path.exists():
        load_snapshot(con, passages_path, documents_path)
    return con


# ---------------------------------------------------------------- reports


def coverage_report(con: sqlite3.Connection, stats: dict | None = None) -> str:
    docs = con.execute(
        "SELECT * FROM documents ORDER BY COALESCE(parent, api_path), api_path"
    ).fetchall()
    s = con.execute(
        "SELECT COUNT(*) n, MIN(word_count) mn, MAX(word_count) mx, AVG(word_count) av,"
        " SUM(word_count BETWEEN 200 AND 400) inr, SUM(word_count < 200) short,"
        " SUM(word_count > 400) long,"
        " SUM(url IS NULL OR url = '') nourl, SUM(updated_at IS NULL OR updated_at = '') nodate"
        " FROM passages"
    ).fetchone()
    failed = [d for d in docs if d["status"] == "failed"]
    lines = [
        "# Ingestion coverage report",
        "",
        f"Generated {_now()}. {ATTRIBUTION}",
        "",
    ]
    if stats:
        lines += [
            "Last run: "
            f"{stats['fetched']} fetched, {stats['unchanged']} unchanged (HTTP 304), "
            f"{stats['failed']} failed, {stats['removed']} removed.",
            "",
        ]
    lines += [
        f"- Pages: {len(docs)} ({len(docs) - len(failed)} stored, {len(failed)} failed)",
        f"- Passages: {s['n']}",
        f"- Words per passage: min {s['mn']}, mean {s['av'] or 0:.0f}, max {s['mx']}",
        f"- Passages of 200-400 words: {s['inr']}; under 200 (rest of page too short to merge):"
        f" {s['short']}; over 400: {s['long']}",
        f"- Passages missing a URL: {s['nourl']}; missing a last-updated date: {s['nodate']}",
        "",
        "| Status | Page | Last updated | Passages |",
        "|---|---|---|---|",
    ]
    for d in docs:
        title = d["title"] or d["api_path"]
        lines.append(
            f"| {d['status']} | [{title}]({d['url'] or WEB + d['api_path']}) | "
            f"{(d['updated_at'] or '')[:10]} | {d['n_passages']} |"
        )
    lines += ["", "## Failures", ""]
    lines += [f"- {d['api_path']}: {d['error']}" for d in failed] or ["None."]
    return "\n".join(lines) + "\n"


def verify_urls(con: sqlite3.Connection, user_agent: str, delay_s: float) -> dict:
    """GET every distinct page URL on www.gov.uk; check for HTTP 200 and that anchors exist."""
    rows = con.execute("SELECT url, anchors FROM passages").fetchall()
    pages: dict[str, set[str]] = {}
    for r in rows:
        page, _, anchor = r["url"].partition("#")
        pages.setdefault(page, set())
        if anchor:
            pages[page].add(anchor)
        pages[page].update(json.loads(r["anchors"] or "[]"))
    client = httpx.Client(timeout=30, headers={"User-Agent": user_agent}, follow_redirects=False)
    bad_pages: list[str] = []
    bad_anchors: list[str] = []
    for page, anchors in sorted(pages.items()):
        r = client.get(page)
        if r.status_code != 200:
            bad_pages.append(f"{page} -> HTTP {r.status_code}")
        else:
            bad_anchors += [f"{page}#{a}" for a in sorted(anchors) if f'id="{a}"' not in r.text]
        time.sleep(delay_s)
    return {
        "checked_at": _now(),
        "pages_checked": len(pages),
        "anchors_checked": sum(len(a) for a in pages.values()),
        "passages": len(rows),
        "bad_pages": bad_pages,
        "bad_anchors": bad_anchors,
    }


# ---------------------------------------------------------------- commands


def _sources(cfg: dict) -> list[dict]:
    with open(repo_path(cfg["paths"]["sources"]), encoding="utf-8") as f:
        return yaml.safe_load(f)["sources"]


def run_ingest(force: bool = False) -> int:
    cfg = load_config()
    con = open_store(cfg)
    fetch = http_fetcher(cfg["ingest"]["user_agent"], cfg["ingest"]["request_delay_s"])
    stats = ingest(_sources(cfg), con, fetch, cfg, force=force)
    export_snapshot(
        con,
        repo_path(cfg["paths"]["snapshot_passages"]),
        repo_path(cfg["paths"]["snapshot_documents"]),
    )
    out = repo_path(cfg["paths"]["coverage"])
    out.write_text(coverage_report(con, stats), encoding="utf-8", newline="\n")
    print(json.dumps(stats))
    print(f"Coverage report written to {out.relative_to(repo_path('.'))}")
    return 1 if stats["failed"] else 0


def run_verify_urls() -> int:
    cfg = load_config()
    con = open_store(cfg)
    res = verify_urls(con, cfg["ingest"]["user_agent"], cfg["ingest"]["request_delay_s"])
    out = repo_path(cfg["paths"]["url_check"])
    out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in res.items()}))
    return 1 if res["bad_pages"] or res["bad_anchors"] else 0
