"""Tests for the bundled DevOps CLI Knowledge Base loader and RAG integration."""

from __future__ import annotations

import ast
import importlib
import importlib.util
import textwrap
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import tree_sitter
import tree_sitter_markdown

from devops_cli.ai.kb import (
    KbFrontMatter,
    get_knowledge_base_dir,
    get_knowledge_base_stats,
    kb_metadata_problems,
    list_knowledge_base_articles,
    load_kb_article,
    load_matched_kb_manuals,
    parse_manual_front_matter,
    reset_uv_lock_cache,
)
from devops_cli.ai.rag.indexer import WorkspaceIndexer


def test_get_knowledge_base_dir() -> None:
    kb_dir = get_knowledge_base_dir()
    assert kb_dir.is_dir()
    assert (kb_dir / "README.md").is_file()
    assert (kb_dir / "devops_cli").is_dir()
    assert (kb_dir / "devops_cli" / "tasks").is_dir()
    assert (kb_dir / "it_domains").is_dir()
    assert (kb_dir / "it_domains" / "topics").is_dir()
    assert (kb_dir / "it_domains" / "tools").is_dir()


def test_load_kb_article_missing_or_invalid() -> None:
    assert load_kb_article("nonexistent/article.md") is None
    # Path traversal protection
    assert load_kb_article("../../outside.md") is None


def test_workspace_indexer_index_knowledge_base(tmp_path: Path) -> None:
    mock_qdrant = MagicMock()
    mock_qdrant.search_points.return_value = []
    mock_embedder = MagicMock()
    mock_embedder.embed_query.return_value = [0.1] * 768
    mock_embedder.embed_batch.return_value = [[0.1] * 768]

    indexer = WorkspaceIndexer(
        qdrant=mock_qdrant,
        embedder=mock_embedder,
        code_collection="test_code",
        docs_collection="test_docs",
        cache_dir=tmp_path,
    )

    results = indexer.index_knowledge_base(force=True)
    assert results["indexed_files"] == 0
    assert results["total_chunks"] == 0
    assert "test_docs" in results["collections"]


def test_kb_missing_directory_and_invalid_category(tmp_path: Path, monkeypatch) -> None:
    """Verify list_knowledge_base_articles and stats when directory is missing."""
    import devops_cli.ai.kb as kb_mod

    # Non-existent category
    assert list_knowledge_base_articles("nonexistent_category") == []

    # Missing directory
    monkeypatch.setattr(kb_mod, "_KB_DIR", tmp_path / "nonexistent_kb")
    assert list_knowledge_base_articles() == []
    assert load_kb_article("any.md") is None
    stats = get_knowledge_base_stats()
    assert stats.exists is False
    assert stats.total_articles == 0


def _child(node: Any, kind: str) -> Any | None:
    """The first child of a tree-sitter node that has the given type."""
    return next((child for child in node.children if child.type == kind), None)


def _python_fences(article: Path) -> list[tuple[int, str]]:
    """Each Python fence in a Markdown article, as the line its code starts on and the code."""
    parser = tree_sitter.Parser(tree_sitter.Language(tree_sitter_markdown.language()))
    fences: list[tuple[int, str]] = []
    stack = [parser.parse(article.read_bytes()).root_node]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        info = _child(node, "info_string") if node.type == "fenced_code_block" else None
        language = _child(info, "language") if info is not None else None
        content = _child(node, "code_fence_content")
        if language is None or language.text != b"python" or content is None:
            continue
        # A fence in a list item keeps the item's indent on every line but its first.
        indent = " " * content.start_point.column
        fences.append(
            (content.start_point.row + 1, textwrap.dedent(indent + content.text.decode()))
        )
    return fences


def _resolves(dotted: str) -> bool:
    """Whether `a.b.c` is an attribute of the module `a.b`, or a module itself."""
    module_name, _, attribute = dotted.rpartition(".")
    try:
        if module_name and hasattr(importlib.import_module(module_name), attribute):
            return True
        return importlib.util.find_spec(dotted) is not None
    except ImportError:
        return False


def _devops_cli_imports(node: ast.AST) -> list[str]:
    """The dotted devops_cli names an import statement brings in."""
    if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "devops_cli":
        return [f"{node.module}.{alias.name}" for alias in node.names]
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names if alias.name.split(".")[0] == "devops_cli"]
    return []


def _unresolved_imports(code: str) -> list[tuple[int, str]]:
    """Each devops_cli name the code imports that does not exist, with its line in the code."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [(exc.lineno or 1, f"does not parse: {exc.msg}")]
    return [
        (node.lineno, name)
        for node in ast.walk(tree)
        for name in _devops_cli_imports(node)
        if not _resolves(name)
    ]


def test_kb_python_examples_import_real_symbols() -> None:
    """Every name a knowledge-base Python example imports from devops_cli exists. `devops ai chat`
    and the harness retrieve these examples, and `from devops_cli.commands.k8s import pods`
    taught agents an import that fails (#956)."""
    kb_dir = get_knowledge_base_dir()
    missing = [
        f"{article.relative_to(kb_dir)}:{start + line - 1}: {name}"
        for article in sorted(kb_dir.rglob("*.md"))
        if "devops_cli" in article.read_text(encoding="utf-8")
        for start, code in _python_fences(article)
        for line, name in _unresolved_imports(code)
    ]

    assert missing == []


def test_kb_front_matter_sources_validation() -> None:
    """KbFrontMatter accepts uppercase HTTPS URLs and rejects non-http(s) sources (#1107)."""
    import pytest
    from pydantic import ValidationError

    from devops_cli.ai.kb import KbFrontMatter

    fm = KbFrontMatter(
        applies_to=("pkg:pypi/typer@0.27.*",),
        sources=("HTTPS://example.com/guide", "http://example.com/manual"),
        reviewed="2026-10-21",
    )
    assert fm.sources == ("HTTPS://example.com/guide", "http://example.com/manual")

    with pytest.raises(ValidationError, match="source URL must start with http:// or https://"):
        KbFrontMatter(
            applies_to=("pkg:pypi/typer@0.27.*",),
            sources=("ftp://example.com/guide",),
            reviewed="2026-10-21",
        )


def test_kb_metadata_problems_reports_missing_dir_unreadable_file_and_bad_front_matter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`kb_metadata_problems` reports missing KB roots, read errors, and missing metadata (#3917)."""
    missing_dir = tmp_path / "missing_kb"
    assert kb_metadata_problems(missing_dir) == [
        f"{missing_dir.resolve()}: knowledge base directory does not exist"
    ]

    kb_dir = tmp_path / "kb"
    kb_dir.mkdir()
    (kb_dir / "README.md").write_text("# Index\n", encoding="utf-8")
    (kb_dir / "valid.md").write_text(
        textwrap.dedent(
            """\
            ---
            applies_to:
              - pkg:pypi/typer@0.27.*
            sources:
              - https://example.com/guide
            reviewed: "2026-10-21"
            tags:
              - cli
            ---
            # Valid
            """
        ),
        encoding="utf-8",
    )
    good_bad = kb_dir / "no_meta.md"
    good_bad.write_text("# Plain article\n", encoding="utf-8")
    unreadable = kb_dir / "unreadable.md"
    unreadable.write_text("# Secret\n", encoding="utf-8")

    real_read_text = Path.read_text

    def fake_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        if self == unreadable:
            raise OSError("permission denied")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    problems = kb_metadata_problems(kb_dir)

    assert len(problems) == 2
    assert any(p.startswith("no_meta.md:") for p in problems)
    assert any(p == "unreadable.md: failed to read (permission denied)" for p in problems)


def _write_fake_kb_page(kb_dir: Path, rel: str, applies_to: list[str]) -> None:
    page = kb_dir / rel
    page.parent.mkdir(parents=True, exist_ok=True)
    specs = "\n".join(f'  - "{spec}"' for spec in applies_to)
    page.write_text(
        textwrap.dedent(
            f"""\
            ---
            applies_to:
            {specs}
            sources:
              - "https://example.com/guide"
            reviewed: "2026-11-29"
            ---
            # Example
            """
        ),
        encoding="utf-8",
    )


def _write_uv_lock(work_dir: Path, packages: dict[str, str]) -> None:
    blocks = [
        f'[[package]]\nname = "{name}"\nversion = "{ver}"\n' for name, ver in packages.items()
    ]
    (work_dir / "uv.lock").write_text("\n".join(blocks), encoding="utf-8")


def test_kb_front_matter_accepts_version_free_entries_and_rejects_malformed() -> None:
    """Version-free `pkg:`, `tool:`, and `k8s` entries pass schema validation (#7232)."""
    from pydantic import ValidationError

    fm = KbFrontMatter(
        applies_to=("pkg:pypi/requests", "tool:ruff", "k8s", "k8s>=1.30"),
        sources=("https://example.com/guide",),
        reviewed="2026-11-29",
    )
    assert fm.applies_to == ("pkg:pypi/requests", "tool:ruff", "k8s", "k8s>=1.30")

    parsed, _body, err = parse_manual_front_matter(
        "---\n"
        "applies_to:\n"
        '  - "pkg:pypi/requests"\n'
        "sources:\n"
        '  - "https://example.com/guide"\n'
        'reviewed: "2026-11-29"\n'
        "---\n# Requests\n"
    )
    assert err is None
    assert parsed is not None
    assert parsed.applies_to == ("pkg:pypi/requests",)

    for bad in ("pkg:pypi/", "tool:", "pkg:requests", "pkg:pypi/requests@", "tool:ruff@", "other"):
        with pytest.raises(ValidationError, match="invalid applies_to specifier syntax"):
            KbFrontMatter(
                applies_to=(bad,),
                sources=("https://example.com/guide",),
                reviewed="2026-11-29",
            )


def test_bare_package_matches_across_lock_updates_and_drifts_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Version-free `pkg:` entries stay matched across lock updates unless missing (#7232)."""
    kb_dir = tmp_path / "kb"
    _write_fake_kb_page(kb_dir, "devops_cli/libraries/requests.md", ["pkg:pypi/requests"])
    monkeypatch.chdir(tmp_path)

    try:
        _write_uv_lock(tmp_path, {"requests": "2.31.0"})
        reset_uv_lock_cache()
        matched_1, drift_1 = load_matched_kb_manuals(kb_dir=kb_dir)
        assert [m.path for m in matched_1] == ["devops_cli/libraries/requests.md"]
        assert drift_1 == []

        _write_uv_lock(tmp_path, {"requests": "2.32.0"})
        reset_uv_lock_cache()
        matched_2, drift_2 = load_matched_kb_manuals(kb_dir=kb_dir)
        assert [m.path for m in matched_2] == ["devops_cli/libraries/requests.md"]
        assert drift_2 == []

        _write_uv_lock(tmp_path, {"httpx2": "2.16.0"})
        reset_uv_lock_cache()
        matched_3, drift_3 = load_matched_kb_manuals(kb_dir=kb_dir)
        assert matched_3 == []
        assert len(drift_3) == 1
        assert "not found in locked inventory" in drift_3[0].reason
    finally:
        reset_uv_lock_cache()


def test_floor_package_spec_matches_at_or_above_floor_and_drifts_below(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Packages stating a floor/ceiling keep drift checking against `uv.lock` (#7232)."""
    kb_dir = tmp_path / "kb"
    _write_fake_kb_page(kb_dir, "devops_cli/libraries/requests.md", ["pkg:pypi/requests@>=2.0"])
    monkeypatch.chdir(tmp_path)

    try:
        _write_uv_lock(tmp_path, {"requests": "2.31.0"})
        reset_uv_lock_cache()
        matched_ok, drift_ok = load_matched_kb_manuals(kb_dir=kb_dir)
        assert [m.path for m in matched_ok] == ["devops_cli/libraries/requests.md"]
        assert drift_ok == []

        _write_uv_lock(tmp_path, {"requests": "1.9.0"})
        reset_uv_lock_cache()
        matched_low, drift_low = load_matched_kb_manuals(kb_dir=kb_dir)
        assert matched_low == []
        assert len(drift_low) == 1
        assert ">=2.0" in drift_low[0].reason
        assert "1.9.0" in drift_low[0].reason
    finally:
        reset_uv_lock_cache()


def test_bare_tool_and_k8s_specifiers_match(tmp_path: Path) -> None:
    """Version-free `tool:` and `k8s` entries match without hardcoded minor ranges (#7232)."""
    kb_dir = tmp_path / "kb"
    _write_fake_kb_page(kb_dir, "it_domains/tools/ruff.md", ["tool:ruff"])
    _write_fake_kb_page(kb_dir, "it_domains/tools/kubectl.md", ["k8s"])
    _write_fake_kb_page(kb_dir, "it_domains/tools/kubectl_floor.md", ["k8s>=1.30"])

    matched, drift = load_matched_kb_manuals(
        kb_dir=kb_dir,
        tool_versions={"ruff": "0.17.0"},
        kubernetes_version="v1.31.0",
    )
    assert sorted(m.path for m in matched) == [
        "it_domains/tools/kubectl.md",
        "it_domains/tools/kubectl_floor.md",
        "it_domains/tools/ruff.md",
    ]
    assert drift == []


def test_bundled_kb_pages_hold_no_exact_minor_range_or_equality_pin() -> None:
    """Bundled KB pages must not pin exact `.*` minor wildcards or `==` versions (#7232)."""
    kb_dir = get_knowledge_base_dir()
    offending: list[str] = []
    for article in sorted(kb_dir.rglob("*.md")):
        if article.name == "README.md":
            continue
        fm, _body, err = parse_manual_front_matter(article.read_text(encoding="utf-8"))
        assert err is None, f"{article}: {err}"
        assert fm is not None, f"{article}: missing front-matter"
        rel = article.relative_to(kb_dir).as_posix()
        for spec in fm.applies_to:
            if spec.endswith(".*") or "==" in spec:
                offending.append(f"{rel}: {spec}")

    assert offending == []


def test_decision_models_page_exists() -> None:
    """The knowledge base holds the decision-model rules manual (#5285)."""
    page = get_knowledge_base_dir() / "devops_cli" / "libraries" / "decision_models.md"
    assert page.is_file()
    text = page.read_text(encoding="utf-8")
    assert "decision model" in text.lower()
    fm, _body, err = parse_manual_front_matter(text)
    assert err is None, f"{page}: {err}"
    assert fm is not None
    assert load_kb_article("devops_cli/libraries/decision_models.md") is not None


def test_knowledge_base_readme_lists_decision_models_page() -> None:
    """The knowledge base README lists decision_models.md in devops_cli/libraries/ (#5285)."""
    readme = (get_knowledge_base_dir() / "README.md").read_text(encoding="utf-8")
    libs_section = readme.split("### CLI Operational Task References")[0]
    assert "devops_cli/libraries/decision_models.md" in libs_section
    assert "decision model" in libs_section.lower()


def test_decision_models_page_has_six_sourced_sections() -> None:
    """The decision-model page states all six rule groups and cites a source URL per section (#5285)."""
    page = get_knowledge_base_dir() / "devops_cli" / "libraries" / "decision_models.md"
    text = page.read_text(encoding="utf-8")
    expected_sections = (
        ("Question Design", "noul.md"),
        ("Thresholds", "confidence"),
        ("Window", "32,000"),
        ("Option Order", "choice.md"),
        ("Score Levels", "score.md"),
        ("Several Questions", "jev-tutorial.md"),
    )
    sections: dict[str, str] = {}
    current_heading = ""
    current_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current_heading:
                sections[current_heading] = "\n".join(current_lines)
            current_heading = line[3:].strip()
            current_lines = []
        elif current_heading:
            current_lines.append(line)
    if current_heading:
        sections[current_heading] = "\n".join(current_lines)

    for prefix, required_token in expected_sections:
        body = next(
            (content for heading, content in sections.items() if prefix.lower() in heading.lower()),
            None,
        )
        assert body is not None, f"Missing section matching {prefix!r}"
        assert "https://" in body, f"Section {prefix!r} must cite a https:// source URL"
        assert required_token.lower() in body.lower(), (
            f"Section {prefix!r} missing expected reference {required_token!r}"
        )


def test_decision_models_page_relative_links_resolve() -> None:
    """Every relative markdown link in decision_models.md resolves to an existing repository file (#5285)."""
    import re

    from tests.support.paths import REPO_ROOT

    page = (
        REPO_ROOT
        / "src"
        / "devops_cli"
        / "ai"
        / "knowledge_base"
        / "devops_cli"
        / "libraries"
        / "decision_models.md"
    )
    text = page.read_text(encoding="utf-8")
    broken: list[str] = []
    for match in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text):
        target = match.group(1).strip()
        if target.startswith(("http://", "https://", "#")):
            continue
        rel_path = target.split("#", 1)[0]
        resolved = (page.parent / rel_path).resolve()
        if not resolved.exists():
            broken.append(target)
    assert broken == []


def test_pydantic_ai_page_links_decision_models_page() -> None:
    """pydantic_ai.md links to decision_models.md (#5285)."""
    text = (get_knowledge_base_dir() / "devops_cli" / "libraries" / "pydantic_ai.md").read_text(
        encoding="utf-8"
    )
    assert "decision_models.md" in text
