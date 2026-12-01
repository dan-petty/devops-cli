"""Tests for collecting the `devops` command lines of Markdown documents and resolving them
statically."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from devops_cli.commands.docs import app as docs_app
from devops_cli.core.command_resolver import (
    ArgvPlaceholder,
    CommandReferenceDefect,
    CommandReferenceFinding,
    module_click_command,
    resolve_devops_argv,
)
from devops_cli.docs.generator import DocGenerator
from devops_cli.docs.markdown_argv_collector import collect_markdown_argv_references
from devops_cli.docs.source_argv_collector import (
    DevopsArgvReference,
    describe_unresolved_references,
)
from devops_cli.main import _COMMAND_SPECS

FIXTURE_MARKDOWN = """\
# Knowledge Base Sample

Run the review pipeline on a branch:

```bash
devops ai review branch --persona devsecops # start devsecops review
devops review verify <session> --index <n> --status MITIGATED
```

For quick queries, use `devops ai rag query "sample query"` inline.
"""

DEFECTIVE_REFERENCE = DevopsArgvReference(
    path="docs/sample.md",
    line=4,
    owner="<markdown>",
    tokens=("nonexistent-cmd", "--invalid-flag"),
)


def test_collect_markdown_argv_references_fixture() -> None:
    """Verify collector parses fenced lines, inline spans, placeholders, and trailing comments."""
    references = collect_markdown_argv_references(FIXTURE_MARKDOWN, "fixture.md")

    expected = [
        (
            "fixture.md",
            6,
            ("ai", "review", "branch", "--persona", "devsecops"),
        ),
        (
            "fixture.md",
            7,
            (
                "review",
                "verify",
                ArgvPlaceholder(expression="<session>"),
                "--index",
                ArgvPlaceholder(expression="<n>"),
                "--status",
                "MITIGATED",
            ),
        ),
        (
            "fixture.md",
            10,
            ("ai", "rag", "query", "sample query"),
        ),
    ]

    actual = [(ref.path, ref.line, ref.tokens) for ref in references]
    assert actual == expected


def test_docs_check_reports_an_unresolved_documented_argv(tmp_path: Path) -> None:
    """Verify `devops docs check` fails and reports an unresolved documented command line."""
    with (
        patch.object(DocGenerator, "generate_all_docs", return_value={}),
        patch(
            "devops_cli.docs.source_argv_collector.collect_source_argv_references",
            return_value=[],
        ),
        patch(
            "devops_cli.docs.markdown_argv_collector.collect_documented_argv_references",
            return_value=[DEFECTIVE_REFERENCE],
        ),
    ):
        ok, errors = DocGenerator().check_docs(tmp_path, check_paths=False)
        result = CliRunner().invoke(docs_app, ["check", "--output-dir", str(tmp_path)])

    expected_errors = describe_unresolved_references([DEFECTIVE_REFERENCE])
    assert (ok, errors, result.exit_code, "docs/sample.md:4" in result.output) == (
        False,
        expected_errors,
        1,
        True,
    )


def test_handwritten_docs_defective_reference_fails_resolution() -> None:
    """Verify defective commands like 'devops pr merge' fail resolution when checked."""
    for module_path, _ in _COMMAND_SPECS.values():
        module_click_command(module_path)

    defective_md = """\
# Defective Documentation
```bash
devops pr merge 123 --squash
devops scan kubelinter -p k8s/
```
"""
    refs = collect_markdown_argv_references(defective_md, "test_defective.md")
    unresolved = describe_unresolved_references(refs)
    assert len(unresolved) == 2


def test_an_option_in_optional_group_brackets_is_validated() -> None:
    """Verify an option written inside a synopsis optional group is checked, not skipped."""
    markdown = """\
```bash
devops gh milestones list [-s <state>]
devops gh milestones list [--no-such-flag]
```
"""
    references = collect_markdown_argv_references(markdown, "x.md")

    assert (
        references[0].tokens,
        [resolve_devops_argv(reference.tokens) for reference in references],
    ) == (
        ("gh", "milestones", "list", "-s", ArgvPlaceholder(expression="<state>]")),
        [
            None,
            CommandReferenceFinding(
                defect=CommandReferenceDefect.UNKNOWN_OPTION,
                command_path="devops gh milestones list",
                token="--no-such-flag",
            ),
        ],
    )


def test_spaced_angle_bracket_placeholders_are_single_placeholder_tokens() -> None:
    """Verify `<plan id>` and nested path placeholders stay single tokens while quoted `<` stays literal."""
    markdown = """\
```bash
devops infra apply dan-petty/homelab ansible/playbooks/<play>.yaml --plan <plan id>
uv run devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml --plan <plan id> --limit gemini.lan
devops infra apply dan-petty/homelab ansible/playbooks/<play name>.yaml [--plan <plan id>]
devops ai rag query "a < b"
```
"""
    references = collect_markdown_argv_references(markdown, "README.md")
    quoted_pair = collect_markdown_argv_references(
        '`devops ai rag query "a < b" "c > d"`', "README.md"
    )

    assert (
        references[0].tokens,
        references[1].tokens,
        references[2].tokens,
        references[3].tokens,
        quoted_pair[0].tokens,
        describe_unresolved_references(references),
    ) == (
        (
            "infra",
            "apply",
            "dan-petty/homelab",
            ArgvPlaceholder(expression="ansible/playbooks/<play>.yaml"),
            "--plan",
            ArgvPlaceholder(expression="<plan id>"),
        ),
        (
            "infra",
            "apply",
            "dan-petty/homelab",
            "ansible/playbooks/14_gvisor.yaml",
            "--plan",
            ArgvPlaceholder(expression="<plan id>"),
            "--limit",
            "gemini.lan",
        ),
        (
            "infra",
            "apply",
            "dan-petty/homelab",
            ArgvPlaceholder(expression="ansible/playbooks/<play name>.yaml"),
            "--plan",
            ArgvPlaceholder(expression="<plan id>]"),
        ),
        ("ai", "rag", "query", "a < b"),
        ("ai", "rag", "query", "a < b", "c > d"),
        [],
    )


def test_docs_check_ignores_angle_bracket_placeholder_and_reads_nested_readme(
    tmp_path: Path,
) -> None:
    """Verify `DocGenerator.check_docs` accepts `<plan id>`, reads `k8s/README.md`, and rejects real extra args."""
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'sample'\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "Use `devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml --plan <plan id>`.\n",
        encoding="utf-8",
    )

    ok_root, errors_root = DocGenerator(tmp_path).check_docs(tmp_path, docs={}, check_argv=True)
    assert (ok_root, errors_root) == (True, [])

    (tmp_path / "k8s").mkdir()
    (tmp_path / "k8s" / "README.md").write_text(
        "Use `devops pr merge 123`.\n",
        encoding="utf-8",
    )
    ok_nested, errors_nested = DocGenerator(tmp_path).check_docs(tmp_path, docs={}, check_argv=True)
    assert (
        ok_nested,
        any("k8s/README.md" in err for err in errors_nested),
    ) == (False, True)

    (tmp_path / "k8s" / "README.md").unlink()
    (tmp_path / "README.md").write_text(
        "Use `devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml extra-arg`.\n",
        encoding="utf-8",
    )
    ok_extra, errors_extra = DocGenerator(tmp_path).check_docs(tmp_path, docs={}, check_argv=True)
    assert (
        ok_extra,
        any("extra-arg" in err for err in errors_extra),
    ) == (False, True)
