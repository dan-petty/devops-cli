"""Tests for collecting the `devops` command lines of Markdown documents and resolving them
statically."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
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
from devops_cli.docs.markdown_argv_collector import (
    collect_markdown_argv_references,
    collect_spec_references,
)
from devops_cli.docs.source_argv_collector import (
    DevopsArgvReference,
    describe_unresolved_references,
)
from devops_cli.main import _COMMAND_SPECS

pytestmark = pytest.mark.live("git")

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
    assert (
        ok,
        [err.message for err in errors],
        result.exit_code,
        "docs/sample.md:4" in result.output,
    ) == (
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
        "Use `devops pr nonexistent 123`.\n",
        encoding="utf-8",
    )
    ok_nested, errors_nested = DocGenerator(tmp_path).check_docs(tmp_path, docs={}, check_argv=True)
    assert (
        ok_nested,
        any("k8s/README.md" in err.message for err in errors_nested),
    ) == (False, True)

    (tmp_path / "k8s" / "README.md").unlink()
    (tmp_path / "README.md").write_text(
        "Use `devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml extra-arg`.\n",
        encoding="utf-8",
    )
    ok_extra, errors_extra = DocGenerator(tmp_path).check_docs(tmp_path, docs={}, check_argv=True)
    assert (
        ok_extra,
        any("extra-arg" in err.message for err in errors_extra),
    ) == (False, True)


SPEC_FIXTURE = """\
### Requirement: A removed command is refused
The command `devops ci` SHALL exit with code 2.

#### Scenario: A person runs a removed command
- **GIVEN** a checkout
- **WHEN** `uv run devops ci --check --only docs` runs
- **THEN** the command exits with code 2 and prints a hint
- **AND** `uv run devops docs check` exits 0

#### Scenario: A typo
- **WHEN** `devops gh prr list` *(example)* runs
- **THEN** the exit code is 2
"""


def test_a_line_of_a_spec_names_a_command_that_runs() -> None:
    """A line of a spec, a requirement line as well as a step line (`GIVEN`, `WHEN`, `THEN`,
    `AND`), names `devops` commands that resolve (#9189, #9242). A span that the mark
    `*(example)*` follows is a wrong input on purpose."""
    references = collect_spec_references(SPEC_FIXTURE, "openspec/specs/sample/spec.md")

    assert [(ref.line, ref.tokens[:1]) for ref in references] == [
        (2, ("ci",)),
        (6, ("ci",)),
        (8, ("docs",)),
    ]
    assert [d.describe() for d in [resolve_devops_argv(r.tokens) for r in references] if d] == [
        "unknown command 'ci' under 'devops'",
        "unknown command 'ci' under 'devops'",
    ]


def test_the_repository_documents_include_the_lines_of_its_specs() -> None:
    """The check of the documented commands reads `openspec/specs`, so a deleted command in a
    requirement or a scenario fails the docs check."""
    from devops_cli.docs.markdown_argv_collector import collect_documented_argv_references
    from tests.support.paths import REPO_ROOT

    paths = {ref.path for ref in collect_documented_argv_references(REPO_ROOT)}

    assert any(path.startswith("openspec/specs/") for path in paths)


SPEC_STEPS = """\
#### Scenario: Each step word and each bullet
- **GIVEN** `devops gone-given` is set
* **WHEN** `devops gone-when` runs
- **THEN** `devops gone-then` exits 0
- **AND** `devops gone-and` exits 0
- **AND** `devops gone-under` _(example)_ exits 2
- **AND** `devops gone-star` *(example)* and `devops gone-second` exit 2
"""


def test_each_step_word_and_bullet_is_read_and_a_mark_skips_only_its_own_span() -> None:
    """A mark of either form after a span skips that span and no other span of the line, and the
    step words `GIVEN`, `WHEN`, `THEN` and `AND` and both bullet forms count (#9189)."""
    references = collect_spec_references(SPEC_STEPS, "openspec/specs/sample/spec.md")

    assert [(ref.line, ref.tokens) for ref in references] == [
        (2, ("gone-given",)),
        (3, ("gone-when",)),
        (4, ("gone-then",)),
        (5, ("gone-and",)),
        (7, ("gone-second",)),
    ]


def test_a_nested_spec_of_a_repository_is_read(tmp_path: Path) -> None:
    """The glob reads `openspec/specs/<area>/<name>/spec.md` as well as `openspec/specs/<name>/spec.md`."""
    from devops_cli.docs.markdown_argv_collector import collect_documented_argv_references

    for name in ("top", "area/nested"):
        spec = tmp_path / "openspec" / "specs" / name / "spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("- **WHEN** `devops gone` runs\n", encoding="utf-8")

    paths = {ref.path for ref in collect_documented_argv_references(tmp_path)}

    assert paths == {"openspec/specs/top/spec.md", "openspec/specs/area/nested/spec.md"}


SPEC_PROSE = """\
## Purpose
The command `devops gone-purpose` is gone.

### Requirement: `devops gone-heading` is gone
A person runs `devops gone-prose` and `devops gone-mark` *(example)* for a refusal.
"""


def test_the_purpose_a_heading_and_a_requirement_of_a_spec_are_read() -> None:
    """The prose of a spec is read as the step lines are, so a requirement cannot name a removed
    command (#9242). The mark skips its own span."""
    references = collect_spec_references(SPEC_PROSE, "openspec/specs/sample/spec.md")

    assert [(ref.line, ref.tokens) for ref in references] == [
        (2, ("gone-purpose",)),
        (4, ("gone-heading",)),
        (5, ("gone-prose",)),
    ]
