import json

import pytest

from agent.ingest import (
    ATTRIBUTION,
    FetchResult,
    connect,
    coverage_report,
    export_snapshot,
    html_to_sections,
    ingest,
    load_snapshot,
    sections_to_chunks,
)

CFG = {"ingest": {"min_words": 200, "max_words": 400}}


def _para(n: int, word: str = "brake") -> str:
    return "<p>" + " ".join([word] * n) + "</p>"


def test_sections_follow_headings_and_keep_anchors():
    html = (
        '<h2 id="a">Brakes</h2>'
        + _para(50)
        + '<h3 id="b">Pedal</h3>'
        + _para(30)
        + "<ul><li>one</li><li>two</li></ul>"
        + '<h2 id="c">Tyres</h2>'
        + _para(10)
    )
    secs = html_to_sections(html)
    assert [s.headings for s in secs] == [["Brakes"], ["Brakes", "Pedal"], ["Tyres"]]
    assert secs[1].anchor == "b"
    assert "- one" in secs[1].blocks[1]


def test_tables_become_pipe_rows():
    html = "<h2>Fees</h2><table><tr><th>Vehicle</th><th>Fee</th></tr>"
    html += "<tr><td>Car</td><td>£54.85</td></tr></table>"
    (sec,) = html_to_sections(html)
    assert sec.blocks == ["Vehicle | Fee\nCar | £54.85"]


def test_small_subsections_merge_within_a_top_level_section():
    html = '<h2 id="top">Brakes</h2>' + "".join(
        f'<h3 id="s{i}">Part {i}</h3>' + _para(80) for i in range(4)
    )
    chunks = sections_to_chunks(html_to_sections(html), 200, 400)
    assert all(200 <= c.words <= 400 for c in chunks)
    assert chunks[0].anchor == "s0"
    assert chunks[0].anchors[:2] == ["s0", "s1"]  # every heading id inside the passage
    assert chunks[0].headings == ["Brakes"]  # common heading of the merged pieces
    assert "Part 1" in chunks[0].text


def test_short_intro_merges_with_next_section_on_the_same_page():
    html = _para(30) + '<h2 id="b">Tyres</h2>' + _para(200)
    (chunk,) = sections_to_chunks(html_to_sections(html), 200, 400)
    assert chunk.headings == [] and "Tyres" in chunk.text


def test_merge_never_exceeds_max_words_counting_the_heading_line():
    html = '<h2 id="a">A</h2>' + _para(150) + '<h2 id="b">Long heading here</h2>' + _para(250)
    chunks = sections_to_chunks(html_to_sections(html), 200, 400)
    assert [c.words for c in chunks] == [150, 250]


def test_short_page_stays_short():
    (chunk,) = sections_to_chunks(html_to_sections('<h2 id="a">A</h2>' + _para(40)), 200, 400)
    assert chunk.words == 40


def test_oversize_section_is_split_and_capped():
    html = '<h2 id="x">Big</h2>' + "".join(_para(100) for _ in range(10))
    chunks = sections_to_chunks(html_to_sections(html), 200, 400)
    assert len(chunks) >= 3
    assert all(c.words <= 400 for c in chunks)


def test_single_giant_paragraph_is_split_on_words():
    chunks = sections_to_chunks(html_to_sections("<h2>X</h2>" + _para(1000)), 200, 400)
    assert all(c.words <= 400 for c in chunks)
    assert sum(c.words for c in chunks) == 1000


GUIDE = {
    "base_path": "/getting-an-mot",
    "title": "Getting an MOT",
    "document_type": "guide",
    "public_updated_at": "2024-11-28T17:41:18+00:00",
    "details": {
        "parts": [
            {"slug": "fees", "title": "MOT costs", "body": '<h2 id="f">Fees</h2>' + _para(250)},
        ]
    },
}

MANUAL = {
    "base_path": "/guidance/manual",
    "title": "MOT inspection manual",
    "document_type": "manual",
    "public_updated_at": "2026-11-27T00:00:00+00:00",
    "details": {
        "body": _para(20),
        "child_section_groups": [
            {
                "child_sections": [
                    {"base_path": "/guidance/manual/1-brakes"},
                    {"base_path": "/guidance/manual/9-buses"},
                ]
            }
        ],
    },
}

BRAKES = {
    "base_path": "/guidance/manual/1-brakes",
    "title": "1. Brakes",
    "document_type": "manual_section",
    "public_updated_at": "2026-06-01T00:00:00+00:00",
    "details": {"body": '<h2 id="b1">1.1 Condition</h2>' + _para(220)},
}

DOCS = {"/getting-an-mot": GUIDE, "/guidance/manual": MANUAL, "/guidance/manual/1-brakes": BRAKES}


class FakeApi:
    """Serves DOCS with ETags and answers 304 to a matching If-None-Match."""

    def __init__(self):
        self.calls: list[tuple[str, str | None]] = []

    def __call__(self, path: str, etag: str | None) -> FetchResult:
        self.calls.append((path, etag))
        if path not in DOCS:
            return FetchResult(404, None, None)
        tag = f'W/"{path}"'
        if etag == tag:
            return FetchResult(304, etag, None)
        return FetchResult(200, tag, DOCS[path])


SOURCES = [
    {"path": "/getting-an-mot", "audience": "motorist"},
    {
        "path": "/guidance/manual",
        "audience": "tester",
        "follow_children": True,
        "exclude_children": ["/guidance/manual/9-buses"],
    },
]


def test_ingest_stores_passages_with_url_date_and_heading_path(tmp_path):
    con = connect(tmp_path / "t.db")
    stats = ingest(SOURCES, con, FakeApi(), CFG)
    assert stats["fetched"] == 3 and stats["failed"] == 0
    fee = con.execute("SELECT * FROM passages WHERE api_path='/getting-an-mot'").fetchone()
    assert fee["url"] == "https://www.gov.uk/getting-an-mot/fees#f"
    assert fee["updated_at"].startswith("2024-11-28")
    assert fee["heading_path"] == "Getting an MOT > MOT costs > Fees"
    brake = con.execute("SELECT * FROM passages WHERE api_path LIKE '%1-brakes'").fetchone()
    assert brake["heading_path"] == "MOT inspection manual > 1. Brakes > 1.1 Condition"
    hits = con.execute("SELECT rowid FROM passages_fts WHERE passages_fts MATCH 'brake'")
    assert len(hits.fetchall()) == con.execute("SELECT COUNT(*) FROM passages").fetchone()[0]


def test_excluded_child_is_never_requested(tmp_path):
    api = FakeApi()
    ingest(SOURCES, connect(tmp_path / "t.db"), api, CFG)
    assert all("9-buses" not in path for path, _ in api.calls)


def test_rerun_sends_etags_and_skips_unchanged_pages(tmp_path):
    con = connect(tmp_path / "t.db")
    api = FakeApi()
    ingest(SOURCES, con, api, CFG)
    before = con.execute("SELECT id, text FROM passages ORDER BY id").fetchall()
    api.calls.clear()
    stats = ingest(SOURCES, con, api, CFG)
    assert stats == {
        "fetched": 0,
        "unchanged": 3,
        "failed": 0,
        "removed": 0,
        "passages_written": 0,
    }
    assert all(etag is not None for _, etag in api.calls)
    after = con.execute("SELECT id, text FROM passages ORDER BY id").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]


def test_force_ignores_etags(tmp_path):
    con = connect(tmp_path / "t.db")
    api = FakeApi()
    ingest(SOURCES, con, api, CFG)
    api.calls.clear()
    stats = ingest(SOURCES, con, api, CFG, force=True)
    assert stats["fetched"] == 3
    assert all(etag is None for _, etag in api.calls)


def test_page_dropped_from_sources_is_removed(tmp_path):
    con = connect(tmp_path / "t.db")
    ingest(SOURCES, con, FakeApi(), CFG)
    stats = ingest(SOURCES[:1], con, FakeApi(), CFG)
    assert stats["removed"] == 2
    assert {r[0] for r in con.execute("SELECT DISTINCT api_path FROM passages")} == {
        "/getting-an-mot"
    }


def test_failure_is_recorded_in_coverage_report(tmp_path):
    con = connect(tmp_path / "t.db")
    stats = ingest([{"path": "/nope"}], con, FakeApi(), CFG)
    assert stats["failed"] == 1
    report = coverage_report(con, stats)
    assert "/nope: HTTP 404" in report
    assert ATTRIBUTION in report


def test_snapshot_round_trip_keeps_etags_so_a_fresh_clone_does_not_refetch(tmp_path):
    con = connect(tmp_path / "a.db")
    ingest(SOURCES, con, FakeApi(), CFG)
    pj, dj = tmp_path / "passages.jsonl", tmp_path / "documents.jsonl"
    export_snapshot(con, pj, dj)
    assert all(json.loads(line)["url"] for line in pj.read_text(encoding="utf-8").splitlines())

    fresh = connect(tmp_path / "b.db")
    n = load_snapshot(fresh, pj, dj)
    assert n == con.execute("SELECT COUNT(*) FROM passages").fetchone()[0]
    stats = ingest(SOURCES, fresh, FakeApi(), CFG)
    assert stats["fetched"] == 0 and stats["unchanged"] == 3


@pytest.mark.parametrize("path", ["data/passages.jsonl", "data/documents.jsonl"])
def test_committed_snapshot_is_complete(path):
    from agent.config import repo_path

    lines = repo_path(path).read_text(encoding="utf-8").splitlines()
    assert lines, f"{path} is empty"
    for line in lines:
        rec = json.loads(line)
        if path.endswith("passages.jsonl"):
            assert rec["url"].startswith("https://www.gov.uk/")
            assert rec["updated_at"]
            assert 0 < rec["word_count"] <= 400
