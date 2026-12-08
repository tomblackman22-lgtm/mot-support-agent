from agent import retrieve as rt
from agent.ingest import connect, store_doc

CFG = {"ingest": {"min_words": 1, "max_words": 400}}


def _store(tmp_path):
    con = connect(tmp_path / "r.db")
    parts = [
        ("fees", "Fees", "The maximum MOT fee for a car is £54.85."),
        ("advisory", "Advisories", "You cannot remove an advisory from the MOT history."),
        ("brakes", "Brakes", "Service brake efficiency for a car first used in 2015 is 58%."),
    ]
    doc = {
        "base_path": "/guide",
        "title": "Guide",
        "document_type": "guide",
        "public_updated_at": "2026-01-01T00:00:00+00:00",
        "details": {
            "parts": [
                {"slug": s, "title": t, "body": f'<h2 id="{s}">{t}</h2><p>{b}</p>'}
                for s, t, b in parts
            ]
        },
    }
    store_doc(con, "/guide", doc, "motorist", None, "E", CFG)
    con.commit()
    return con


def _cfg(top_k, extra):
    return lambda: {"retrieve": {"top_k": top_k, "question_only_extra": extra}}


def _ids(con, r):
    return [
        con.execute("SELECT heading_path FROM passages WHERE id=?", (p.id,)).fetchone()[0]
        for p in r.passages
    ]


def test_question_only_search_adds_passages_the_rewrite_pushed_out(tmp_path, monkeypatch):
    con = _store(tmp_path)
    # The rewrite keywords all point at the fees passage; the question is about advisories.
    monkeypatch.setattr(rt, "rewrite", lambda q, c=None: (["maximum MOT fee", "car", "54.85"], 0.0))
    question = "Can I remove an advisory?"

    monkeypatch.setattr(rt, "load_config", _cfg(1, 0))
    base = rt.retrieve(question, con)
    monkeypatch.setattr(rt, "load_config", _cfg(1, 1))
    union = rt.retrieve(question, con)

    assert len(base.passages) == 1
    assert len(union.passages) == 2
    assert union.passages[0].id == base.passages[0].id  # the baseline order is kept
    assert any("Advisories" in h for h in _ids(con, union))


def test_no_duplicates_when_both_searches_agree(tmp_path, monkeypatch):
    con = _store(tmp_path)
    monkeypatch.setattr(rt, "load_config", _cfg(3, 2))
    r = rt.retrieve("service brake efficiency 2015", con, use_rewrite=False)
    ids = [p.id for p in r.passages]
    assert len(ids) == len(set(ids))
