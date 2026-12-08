"""Thin wrapper over the Anthropic Messages API: JSON-schema output plus token and cost logging."""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from agent.config import load_config, repo_path

# ANTHROPIC_API_KEY is the SDK's usual variable. Some hosts (including the Claude desktop app)
# strip it from the shells they start, so a project-specific name is accepted as a fallback.
KEY_VARIABLES = ("ANTHROPIC_API_KEY", "MOT_AGENT_ANTHROPIC_KEY")


class MissingApiKey(RuntimeError):
    pass


def api_key() -> str | None:
    return next((os.environ[v] for v in KEY_VARIABLES if os.environ.get(v)), None)


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0  # includes thinking tokens
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    @property
    def usd(self) -> float:
        price = load_config()["pricing_usd_per_mtok"].get(self.model)
        if not price:
            raise KeyError(f"no price for model {self.model} in config.yaml")
        return (
            self.input_tokens * price["input"]
            + self.cache_creation_input_tokens * price["cache_write"]
            + self.cache_read_input_tokens * price["cache_read"]
            + self.output_tokens * price["output"]
        ) / 1_000_000


_client = None
_log_lock = threading.Lock()  # evaluation runs call the model from several threads


def get_client():
    global _client
    if _client is None:
        key = api_key()
        if not key:
            raise MissingApiKey(
                "No API key found. Set ANTHROPIC_API_KEY (or MOT_AGENT_ANTHROPIC_KEY)."
            )
        import anthropic

        _client = anthropic.Anthropic(api_key=key, max_retries=4)
    return _client


def call_json(
    stage: str,
    model: str,
    system: str,
    user: str,
    schema: dict,
    *,
    effort: str | None = None,
    max_tokens: int = 8000,
    client=None,
    log_extra: dict | None = None,
) -> tuple[dict[str, Any], Usage]:
    """One Messages call constrained to a JSON schema. Returns (parsed JSON, usage).

    A refusal or a truncated response returns {"_refusal": True} or {"_truncated": True},
    which callers turn into an escalation.
    """
    client = client or get_client()
    output_config: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
    if effort:
        output_config["effort"] = effort
    t0 = time.monotonic()
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config=output_config,
    )
    latency = time.monotonic() - t0
    u = resp.usage
    usage = Usage(
        model=model,
        input_tokens=getattr(u, "input_tokens", 0) or 0,
        output_tokens=getattr(u, "output_tokens", 0) or 0,
        cache_read_input_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_creation_input_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )
    log_cost(stage, usage, latency, resp.stop_reason, getattr(resp, "_request_id", None), log_extra)
    if resp.stop_reason == "refusal":
        return {"_refusal": True}, usage
    if resp.stop_reason == "max_tokens":
        return {"_truncated": True}, usage
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return json.loads(text), usage


def log_cost(
    stage: str,
    usage: Usage,
    latency: float,
    stop: str | None,
    request_id: str | None = None,
    extra: dict | None = None,
) -> None:
    cfg = load_config()
    path = repo_path(cfg["cost_log"])
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "stage": stage,
        "model": usage.model,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_read": usage.cache_read_input_tokens,
        "cache_write": usage.cache_creation_input_tokens,
        "usd": round(usage.usd, 6),
        "latency_s": round(latency, 2),
        "stop_reason": stop,
        "request_id": request_id,
        **(extra or {}),
    }
    with _log_lock, open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec) + "\n")
