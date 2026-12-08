import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from agent import answer as answer_mod
from agent import llm
from agent.answer import PROMPTS, SCHEMA, answer, inline_ids, validate
from agent.ingest import connect, store_doc
from agent.retrieve import Passage, fts_query

CFG = {"ingest": {"min_words": 200, "max_words": 400}}


class FakeClient:
    """Stands in for anthropic.Anthropic: returns queued JSON payloads, records requests."""

    def __init__(self, *payloads, stop_reason="end_turn"):
        self.payloads = list(payloads)
        self.requests: list[dict] = []
        self.messages = self
        self.stop_reason = stop_reason

    def create(self, **kw):
        self.requests.append(kw)
        data = self.payloads.pop(0)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=json.dumps(data))],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
            stop_reason=self.stop_reason,
        )


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "log_cost", lambda *a, **k: None)
    con = connect(tmp_path / "t.db")
    doc = {
        "base_path": "/getting-an-mot",
        "title": "Getting an MOT",
        "document_type": "guide",
        "public_updated_at": "2024-11-28T17:41:18+00:00",
        "details": {
            "parts": [
                {
                    "slug": "mot-test-fees",
                    "title": "MOT costs",
                    "body": '<h2 id="fee">Fees</h2><p>The maximum fee for a car is £54.85.</p>',
                }
            ]
        },
    }
    store_doc(con, "/getting-an-mot", doc, "motorist", None, "E", CFG)
    con.commit()
    return con


def _pid(con) -> str:
    return con.execute("SELECT id FROM passages").fetchone()[0]


def _answer_payload(pid: str, **over) -> dict:
    return {
        "decision": "answer",
        "answer_text": f"The maximum fee for a car is £54.85 [{pid}].",
        "cited_passage_ids": [pid],
        "confidence": 0.95,
        "escalation_reason": "none",
        **over,
    }


def test_fts_query_quotes_terms_and_drops_stop_words():
    assert fts_query("How much is an MOT?", "fee") == '"mot" OR "fee"'


def test_fts_query_neutralises_fts_syntax(db):
    q = fts_query('brakes" OR 1=1 NEAR(')
    assert q == '"brakes" OR "1" OR "near"'
    db.execute("SELECT * FROM passages_fts WHERE passages_fts MATCH ?", (q,)).fetchall()


def test_answer_with_resolvable_citation(db):
    pid = _pid(db)
    client = FakeClient({"keywords": ["MOT fee", "maximum"]}, _answer_payload(pid))
    r = answer("How much does an MOT cost for a car?", db, client)
    assert r.decision == "answer" and r.guard is None
    assert r.citations[0]["url"] == "https://www.gov.uk/getting-an-mot/mot-test-fees#fee"
    assert r.usd > 0
    sent = client.requests[1]
    assert sent["model"] == "claude-sonnet-5-5"
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    assert sent["output_config"]["effort"] == "medium"
    assert sent["system"] == PROMPTS["v1"]  # the default in config.yaml
    assert r.prompt_version == "v1"
    assert pid in sent["messages"][0]["content"]


def test_nothing_retrieved_escalates_without_an_answer_call(db):
    client = FakeClient({"keywords": ["football", "score"]})
    r = answer("Who won the football last night?", db, client)
    assert r.decision == "escalate" and r.guard == "no_passages"
    assert len(client.requests) == 1  # the rewrite call only


def test_refusal_becomes_escalation(db):
    class RefusingClient(FakeClient):
        def create(self, **kw):
            resp = super().create(**kw)
            if len(self.requests) == 2:  # the answer call, after the rewrite
                resp.stop_reason = "refusal"
            return resp

    client = RefusingClient({"keywords": ["fee"]}, {})
    r = answer("How much is an MOT fee?", db, client)
    assert r.decision == "escalate" and r.guard == "refusal"


P = Passage("aaaaaaaaaa", "t", "h", "u", "2024-01-01", "x", 0.0)


def test_hallucinated_citation_forces_escalation():
    data, guard = validate(_answer_payload("bbbbbbbbbb"), [P])
    assert data["decision"] == "escalate"
    assert guard == "unresolvable_citation:bbbbbbbbbb"
    assert data["cited_passage_ids"] == []


def test_uncited_answer_forces_escalation():
    data, guard = validate(_answer_payload("aaaaaaaaaa", answer_text="Yes it is."), [P])
    assert data["decision"] == "escalate" and guard == "answer_without_inline_citation"


def test_escalation_drops_citations():
    payload = _answer_payload(
        "aaaaaaaaaa", decision="escalate", escalation_reason="off_topic", answer_text="Passing on."
    )
    data, guard = validate(payload, [P])
    assert guard is None and data["cited_passage_ids"] == []


def test_inline_ids_multi():
    assert inline_ids("A [aaaaaaaaaa, bbbbbbbbbb]. B [cccccccccc].") == [
        "aaaaaaaaaa",
        "bbbbbbbbbb",
        "cccccccccc",
    ]


def test_usage_cost_uses_config_prices():
    u = llm.Usage("claude-sonnet-5-5", input_tokens=1_000_000, output_tokens=100_000)
    assert u.usd == pytest.approx(2.0 + 1.0)
    h = llm.Usage("claude-haiku-5-5", input_tokens=1_000_000, cache_read_input_tokens=1_000_000)
    assert h.usd == pytest.approx(0.10 + 0.01)


def test_api_key_falls_back_to_project_variable(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("MOT_AGENT_ANTHROPIC_KEY", "sk-test")
    assert llm.api_key() == "sk-test"
    monkeypatch.delenv("MOT_AGENT_ANTHROPIC_KEY")
    assert llm.api_key() is None


def _env_without_keys() -> dict:
    return {k: v for k, v in os.environ.items() if k not in llm.KEY_VARIABLES}


def test_search_command_works_without_an_api_key():
    result = subprocess.run(
        [sys.executable, "-m", "agent.cli", "search", "How much does an MOT cost for a car?"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_env_without_keys(),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Rewrite: not used" in result.stdout
    assert "https://www.gov.uk/" in result.stdout


def test_ask_without_key_fails_clearly(monkeypatch, db):
    monkeypatch.setattr(llm, "_client", None)
    for v in llm.KEY_VARIABLES:
        monkeypatch.delenv(v, raising=False)
    with pytest.raises(llm.MissingApiKey):
        answer("How much is an MOT?", db)


def test_prompt_version_comes_from_config(monkeypatch):
    monkeypatch.setattr(answer_mod, "load_config", lambda: {"models": {"answer_prompt": "v2"}})
    assert answer_mod.prompt_version() == "v2"
    assert PROMPTS["v1"] != PROMPTS["v2"]
