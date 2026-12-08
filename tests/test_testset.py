from pathlib import Path

import pytest

from agent.config import repo_path
from agent.ingest import open_store
from agent.testset import COLUMNS, gold_urls, load, resolve, review_rows, validate

FEES = "https://www.gov.uk/getting-an-mot/mot-test-fees"


@pytest.fixture(scope="module")
def con():
    return open_store()


@pytest.fixture(scope="module")
def rows():
    return load(repo_path("evals/testset.csv"))


def test_committed_testset_is_valid(rows, con):
    assert validate(rows, con) == []


def test_gold_urls_split_on_separator():
    row = {"gold_source_url": f"{FEES} | https://www.gov.uk/x#y"}
    assert gold_urls(row) == [FEES, "https://www.gov.uk/x#y"]


def test_resolve_page_anchor_and_missing(con):
    res = resolve([FEES, f"{FEES}#no-such-anchor", "https://www.gov.uk/nope"], con)
    assert res.page_only == [FEES]
    assert res.unresolved == [f"{FEES}#no-such-anchor", "https://www.gov.uk/nope"]
    assert res.passage_ids


def test_validate_catches_bad_rows(con):
    bad = [dict.fromkeys(COLUMNS, "") | {"id": "X1", "category": "answerable"}]
    errors = validate(bad, con)
    assert any("expected 100 rows" in e for e in errors)
    assert any("expected_decision must be one of" in e for e in errors)


def test_load_rejects_wrong_columns(tmp_path: Path):
    p = tmp_path / "t.csv"
    p.write_text("id,question\nT1,q\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load(p)


def test_review_puts_flagged_rows_first(rows, con):
    review = review_rows(rows, con, notes={"T050": "check me"}, suggestions={"T050": "edit"})
    assert review[0]["id"] == "T050"
    assert review[0]["certainty"] == "low"
    assert [r["rank"] for r in review] == list(range(1, 101))
