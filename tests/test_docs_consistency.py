"""Lightweight documentation and UI copy consistency checks."""

from __future__ import annotations

import re
from pathlib import Path

from memory_customs import agent_access

ROOT = Path(__file__).resolve().parent.parent


def _markdown_files() -> list[Path]:
    return [
        ROOT / "README.md",
        ROOT / "JUDGE.md",
        ROOT / "AGENTS.md",
        ROOT / "docs" / "PRIOR_ART.md",
        ROOT / "deploy" / "sprites" / "README.md",
        *sorted((ROOT / "docs").glob("*.md")),
    ]


def test_canonical_docs_exist_and_old_paths_are_archived():
    for rel in (
        "docs/GLOSSARY.md",
        "docs/UI_GUIDE.md",
        "docs/ARCHITECTURE.md",
        "docs/API.md",
        "docs/AGENT_ACCESS.md",
        "docs/OPERATIONS.md",
        "docs/VERIFICATION.md",
        "docs/PRIOR_ART.md",
    ):
        assert (ROOT / rel).exists(), rel
    assert not (ROOT / "docs" / "MCP.md").exists()
    assert not (ROOT / "docs" / "EVAL.md").exists()
    readme = (ROOT / "README.md").read_text()
    assert "docs/GLOSSARY.md" in readme
    assert "docs/UI_GUIDE.md" in readme
    assert "docs/ARCHITECTURE.md" in readme


def test_relative_markdown_links_resolve():
    link_re = re.compile(r"\[[^\]]*\]\(([^)\s]+)")
    missing = []
    for path in _markdown_files():
        if not path.exists():
            continue
        for target in link_re.findall(path.read_text()):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                missing.append(f"{path.relative_to(ROOT)} -> {target}")
    assert missing == []


def test_scope_copy_matches_canonical_docs():
    glossary = (ROOT / "docs" / "GLOSSARY.md").read_text()
    access_doc = (ROOT / "docs" / "AGENT_ACCESS.md").read_text()
    for scope, note in agent_access.SCOPE_NOTES.items():
        assert f"| `{scope}` | {note} |" in glossary, scope
        assert note in access_doc, scope


def test_ui_templates_use_shared_macros_css_and_canonical_labels():
    templates = ROOT / "src" / "memory_customs" / "templates"
    control = (templates / "control_room.html").read_text()
    access = (templates / "_access_workspace.html").read_text()
    guardrails = (templates / "_guardrails.html").read_text()
    reminders = (templates / "_owner_notifications.html").read_text()
    passport_page = (templates / "passport_verify.html").read_text()
    receipt_page = (templates / "receipt_verify.html").read_text()
    macros = (templates / "_macros.html").read_text()
    design = (
        ROOT / "src" / "memory_customs" / "static" / "design.css"
    ).read_text()

    assert "macro state_badge" in macros
    assert "mc-badge" in design
    for page in (control, passport_page, receipt_page):
        assert '/static/design.css' in page
        assert '_macros.html' in page
    assert 'include "_access_workspace.html"' in control
    assert 'include "_guardrails.html"' in control
    assert 'include "_owner_notifications.html"' in control
    assert "state_badge(g.status)" in access
    assert "state_badge(pp.status)" in access

    all_owner_copy = control + access + guardrails + reminders
    for old in (
        "Agent access — memory passports",
        "Export a signed passport",
        "Signed passports",
        "Pause new agent proposals",
        "Memory controls",
        "View as agent",
        "refresh owner digest",
    ):
        assert old not in all_owner_copy, old
    for new in (
        "Agent access",
        "Connect an agent",
        "Share a snapshot",
        "Preview an action",
        "Activity",
        "Issue a memory passport",
        "Pause new agent drafts",
        "Guardrails",
        "issue fresh passport ↗",
        "Reminders &amp; digest",
        "Review drafts",
        "Blocked by scan",
    ):
        assert new in all_owner_copy, new
    assert "scratch" not in design.lower()


def test_api_doc_lists_every_route():
    app_source = (
        ROOT / "src" / "memory_customs" / "app.py"
    ).read_text()
    api_doc = (ROOT / "docs" / "API.md").read_text()
    routes = re.findall(
        r'@app\.(?:get|post|put|delete)\("([^"]+)"', app_source
    )
    missing = [
        route
        for route in routes
        if not re.search(
            rf"`(?:GET|POST|PUT|DELETE) {re.escape(route)}`", api_doc
        )
    ]
    assert missing == []
