import os
import subprocess
import sys

import pytest

from agent import __version__
from agent.cli import main


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_cli_runs_without_api_key():
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    result = subprocess.run(
        [sys.executable, "-m", "agent.cli"], capture_output=True, text=True, env=env, check=False
    )
    assert result.returncode == 0
    assert "usage: agent" in result.stdout


def test_ask_without_key_gives_a_plain_message(monkeypatch, capsys):
    from agent.cli import main
    from agent.llm import KEY_VARIABLES

    for name in KEY_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    assert main(["ask", "How much does an MOT cost?", "--no-rewrite"]) == 2
    err = capsys.readouterr().err
    assert "No API key found" in err
    assert "Traceback" not in err
