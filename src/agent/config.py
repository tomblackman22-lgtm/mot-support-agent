"""Load config.yaml from the repository root (override with the AGENT_CONFIG variable)."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


@cache
def load_config(path: str | None = None) -> dict[str, Any]:
    cfg_path = Path(path or os.environ.get("AGENT_CONFIG") or ROOT / "config.yaml")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for key in ("paths", "ingest", "models", "retrieve", "pricing_usd_per_mtok"):
        if key not in cfg:
            raise ValueError(f"config is missing the required section: {key}")
    return cfg


def repo_path(rel: str | Path) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else ROOT / p
