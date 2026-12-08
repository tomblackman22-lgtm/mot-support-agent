import re

from agent.config import repo_path
from agent.demo import build


def test_page_is_self_contained_and_offline():
    html = build()
    # Nothing is loaded from elsewhere: no external scripts, styles, fonts or images.
    assert not re.search(r"<script[^>]+src=", html)
    assert not re.search(r"<link\b", html)
    assert not re.search(r"<img\b|<iframe\b", html)
    assert "@import" not in html
    assert not re.search(r"url\(\s*['\"]?https?:", html)
    assert "fetch(" not in html and "XMLHttpRequest" not in html


def test_page_has_the_required_parts():
    html = build()
    for tab in ("Overview", "Examples", "Evaluation", "How it works"):
        assert f">{tab}</button>" in html
    assert "Open Government Licence v3.0" in html
    assert "prefers-color-scheme: dark" in html and ':root[data-theme="dark"]' in html
    assert "__DATA__" not in html and "__REPO__" not in html


def test_committed_page_is_up_to_date():
    committed = repo_path("docs/index.html").read_text(encoding="utf-8")
    assert committed == build(), "run `agent demo` to rebuild docs/index.html"
