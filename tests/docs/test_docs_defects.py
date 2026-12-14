"""Tests for `DocDefect` records and `DocsCheckDocument` (#9546)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from devops_cli.docs.defects import (
    DOCS_CHECK_DOCUMENT_VERSION,
    RULE_CODE_SPAN_PATH,
    RULE_MISSING_GENERATED_DOC,
    RULE_MISSING_INDEX_LINK,
    RULE_SCHEDULE_ROW,
    RULE_STALE_GENERATED_DOC,
    RULE_STALE_ISSUE_CUE,
    RULE_UNKNOWN_ENV_VAR,
    RULE_UNKNOWN_OPTION,
    RULE_UNKNOWN_SETTING_KEY,
    RULE_UNRESOLVED_ARGV,
    DocDefect,
    DocsCheckDocument,
)
from devops_cli.docs.generator import DocGenerator
from devops_cli.docs.path_collector import (
    check_documented_env_vars,
    check_documented_flags,
    check_documented_paths,
    check_documented_settings,
)
from devops_cli.docs.schedule_rows import check_schedule_rows
from devops_cli.docs.source_argv_collector import DevopsArgvReference, describe_unresolved_defects
from devops_cli.docs.stale_issue import check_stale_issue_cues
from tests.support.fakes.process import ProcessAnswer, ProcessFake


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _seed_tracked(process_fake: ProcessFake, tracked_paths: list[str]) -> None:
    listing = "\0".join(tracked_paths) + "\0"
    process_fake.answer(
        lambda call: "git" in call.argv and "ls-files" in call.argv,
        ProcessAnswer(returncode=0, stdout=listing),
    )


def test_collector_record_has_root_relative_path_and_no_test_root(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Each collector record holds a path from the root and no absolute part of the test root."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/GUIDE.md",
        "Broken `src/devops_cli/not_there.py`.\n"
        "Bad `DEVOPS_CLI_NOT_REAL`.\n"
        "Bad `ai.not_real_key`.\n"
        "| `devops docs check` | `--not-real-opt` |\n"
        "Not yet (#4563)\n",
    )
    _seed_tracked(process_fake, ["pyproject.toml", "docs/GUIDE.md", "src/devops_cli/present.py"])

    path_defects = check_documented_paths(tmp_path)
    env_defects = check_documented_env_vars(tmp_path)
    setting_defects = check_documented_settings(tmp_path)
    flag_defects = check_documented_flags(tmp_path)
    stale_defects = check_stale_issue_cues(
        tmp_path, ["openspec/changes/archive/2026-12-03-4563-budget/proposal.md"]
    )
    argv_defects = describe_unresolved_defects(
        [DevopsArgvReference(path="docs/GUIDE.md", line=1, owner="<markdown>", tokens=("nope",))]
    )

    root_text = str(tmp_path)
    for defect, expected_rule, expected_line in [
        (path_defects[0], RULE_CODE_SPAN_PATH, 1),
        (env_defects[0], RULE_UNKNOWN_ENV_VAR, 2),
        (setting_defects[0], RULE_UNKNOWN_SETTING_KEY, 3),
        (flag_defects[0], RULE_UNKNOWN_OPTION, 4),
        (stale_defects[0], RULE_STALE_ISSUE_CUE, 5),
        (argv_defects[0], RULE_UNRESOLVED_ARGV, 1),
    ]:
        assert isinstance(defect, DocDefect)
        assert defect.path == "docs/GUIDE.md"
        assert defect.line == expected_line
        assert defect.rule == expected_rule
        assert root_text not in defect.path
        assert root_text not in defect.message
        assert not Path(defect.path).is_absolute()


def test_schedule_row_and_generated_doc_defects_use_root_relative_paths(tmp_path: Path) -> None:
    """Schedule row, stale, missing, and missing-index defects carry structured fields."""
    _write(
        tmp_path,
        "docs/ROADMAP_WORKFLOW.md",
        "# Workflow\n\n## Pipeline table\n\n"
        "| Job row | Due predicate | Issue |\n"
        "| --- | --- | --- |\n"
        "| `demo` | Schedule at 01:00 UTC daily | Built |\n",
    )
    sched = check_schedule_rows(tmp_path)
    assert len(sched) == 1
    assert sched[0].path == "docs/ROADMAP_WORKFLOW.md"
    assert sched[0].line == 7
    assert sched[0].rule == RULE_SCHEDULE_ROW

    docs_dir = tmp_path / "docs"
    _write(tmp_path, "docs/commands/k8s.md", "stale\n")
    _write(
        tmp_path,
        "docs/index.md",
        "# Index\n\n<!-- GENERATED_INDEX_START -->\n- [CLI](CLI_REFERENCE.md)\n<!-- GENERATED_INDEX_END -->\n",
    )
    ok, defects = DocGenerator(tmp_path).check_docs(
        docs_dir,
        docs={"commands/k8s.md": "# fresh\n", "CLI_REFERENCE.md": "# ref\n"},
        check_argv=False,
        check_paths=False,
    )
    assert ok is False
    by_rule = {d.rule: d for d in defects}
    assert by_rule[RULE_STALE_GENERATED_DOC].path == "docs/commands/k8s.md"
    assert by_rule[RULE_STALE_GENERATED_DOC].line is None
    assert str(tmp_path) not in by_rule[RULE_STALE_GENERATED_DOC].message
    assert by_rule[RULE_MISSING_GENERATED_DOC].path == "docs/CLI_REFERENCE.md"
    assert by_rule[RULE_MISSING_GENERATED_DOC].line is None
    assert by_rule[RULE_MISSING_INDEX_LINK].path == "docs/index.md"
    assert by_rule[RULE_MISSING_INDEX_LINK].line is None


def test_relative_doc_path_falls_back_when_output_dir_is_outside_root(tmp_path: Path) -> None:
    """When `output_dir` is outside `root_dir`, record paths fall back to output-relative or name."""
    root_dir = tmp_path / "repo"
    out_dir = tmp_path / "outside"
    root_dir.mkdir()
    out_dir.mkdir()
    gen = DocGenerator(root_dir)
    ok, defects = gen.check_docs(
        out_dir,
        docs={"CLI_REFERENCE.md": "# ref\n"},
        check_argv=False,
        check_paths=False,
    )
    assert ok is False
    assert defects[0].path == "CLI_REFERENCE.md"
    assert gen._relative_doc_path(tmp_path / "elsewhere" / "page.md", out_dir) == "page.md"


def test_document_accepts_unknown_keys_and_rejects_wrong_shape() -> None:
    """`DocsCheckDocument` keeps version 1, ignores extra keys, and rejects wrong shapes."""
    parsed = DocsCheckDocument.model_validate(
        {
            "version": DOCS_CHECK_DOCUMENT_VERSION,
            "extra_top": True,
            "defects": [
                {
                    "path": "docs/TESTING.md",
                    "line": 10,
                    "rule": RULE_CODE_SPAN_PATH,
                    "message": "docs/TESTING.md:10: bad",
                    "severity": "error",
                }
            ],
        }
    )
    assert parsed.version == 1
    assert len(parsed.defects) == 1
    assert parsed.defects[0].path == "docs/TESTING.md"

    with pytest.raises(ValidationError, match="version"):
        DocsCheckDocument.model_validate({"version": 2, "defects": []})
    with pytest.raises(ValidationError, match="defects"):
        DocsCheckDocument.model_validate({"version": 1})
