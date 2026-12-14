"""`devops docs generate` writes the generated block of a hand-written page (#5165).

The job success page holds the grade table of `roadmap/job_grade.py` between its markers, so
`devops docs check` fails when the table of the code and the page differ.
"""

from __future__ import annotations

from pathlib import Path

from devops_cli.docs.defects import RULE_STALE_GENERATED_DOC, DocDefect
from devops_cli.docs.generator import JOB_SUCCESS_PAGE, DocGenerator
from devops_cli.roadmap.job_grade import (
    GRADE_TABLE_END,
    GRADE_TABLE_START,
    render_grade_table,
)


def _page(root: Path, text: str) -> Path:
    page = root / "docs" / JOB_SUCCESS_PAGE
    page.parent.mkdir(parents=True)
    page.write_text(text, encoding="utf-8")
    return page


def test_the_job_success_page_gets_the_grade_table(tmp_path: Path) -> None:
    """The generator gives the page with the table of the code between its markers."""
    _page(tmp_path, f"# Success\n\n{GRADE_TABLE_START}\nold\n{GRADE_TABLE_END}\n")

    assert DocGenerator(tmp_path).synced_blocks() == {
        JOB_SUCCESS_PAGE: (
            f"# Success\n\n{GRADE_TABLE_START}\n\n{render_grade_table()}\n\n{GRADE_TABLE_END}\n"
        )
    }


def test_a_stale_grade_table_fails_the_docs_check(tmp_path: Path) -> None:
    """A page whose table is not the table of the code is out of date."""
    _page(tmp_path, f"# Success\n\n{GRADE_TABLE_START}\nold\n{GRADE_TABLE_END}\n")
    generator = DocGenerator(tmp_path)

    ok, errors = generator.check_docs(tmp_path / "docs", docs=generator.synced_blocks())

    expected_path = f"docs/{JOB_SUCCESS_PAGE}"
    assert (ok, errors) == (
        False,
        [
            DocDefect(
                path=expected_path,
                line=None,
                rule=RULE_STALE_GENERATED_DOC,
                message=f"Out-of-date documentation file: {expected_path} differs from generated content.",
            )
        ],
    )


def test_a_page_with_no_markers_is_not_synced(tmp_path: Path) -> None:
    """A page with no markers gives no generated block."""
    _page(tmp_path, "# Success\n")

    assert DocGenerator(tmp_path).synced_blocks() == {}


def test_quality_limits_block_reads_all_six_limits_and_rule_sentence(tmp_path: Path) -> None:
    """The quality-limits block reads the six limits from pyproject.toml and CONST_AGENTS_MD_MAX_CHARS."""
    from devops_cli.docs.quality_limits import render_quality_limits_block
    from tests.support.paths import REPO_ROOT

    pyproject_copy = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    target = tmp_path / "pyproject.toml"
    target.write_text(pyproject_copy, encoding="utf-8")

    block = render_quality_limits_block(target)

    for expected in ("85", "90", "10", "4", "100", "4,500", "pyproject.toml", "constants.py"):
        assert expected in block
    assert "do not copy" in block.lower()
    assert "link" in block.lower()


def test_quality_limits_block_reflects_changed_fail_under(tmp_path: Path) -> None:
    """Changing fail_under in pyproject.toml immediately updates the rendered block."""
    from devops_cli.docs.quality_limits import render_quality_limits_block

    pyproject_file = tmp_path / "pyproject.toml"
    pyproject_file.write_text(
        "[tool.coverage.report]\nfail_under = 80\n\n"
        "[tool.diff_cover]\nfail_under = 90\n\n"
        "[tool.ruff]\nline-length = 100\n\n"
        "[tool.ruff.lint.mccabe]\nmax-complexity = 10\n\n"
        "[tool.ruff.lint.pylint]\nmax-nested-blocks = 4\n",
        encoding="utf-8",
    )

    block = render_quality_limits_block(pyproject_file)
    assert "80" in block


def test_stale_quality_limits_block_in_contributing_fails_docs_check(tmp_path: Path) -> None:
    """A stale QUALITY_LIMITS block in CONTRIBUTING.md fails check_docs and names CONTRIBUTING.md."""
    from devops_cli.docs.quality_limits import QUALITY_LIMITS_END, QUALITY_LIMITS_START

    (tmp_path / "docs").mkdir(parents=True)
    contrib = tmp_path / "CONTRIBUTING.md"
    contrib.write_text(
        f"# Contributing\n\n{QUALITY_LIMITS_START}\nstale\n{QUALITY_LIMITS_END}\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        "[tool.coverage.report]\nfail_under = 85\n\n"
        "[tool.diff_cover]\nfail_under = 90\n\n"
        "[tool.ruff]\nline-length = 100\n\n"
        "[tool.ruff.lint.mccabe]\nmax-complexity = 10\n\n"
        "[tool.ruff.lint.pylint]\nmax-nested-blocks = 4\n",
        encoding="utf-8",
    )

    generator = DocGenerator(tmp_path)
    ok, errors = generator.check_docs(tmp_path / "docs", docs=generator.synced_blocks())

    assert ok is False
    assert any("CONTRIBUTING.md" in err.message for err in errors)

    # Also covers fallback pyproject lookup when tmp_path lacks pyproject.toml
    (tmp_path / "pyproject.toml").unlink()
    fallback_blocks = DocGenerator(tmp_path).synced_blocks()
    assert "CONTRIBUTING.md" in fallback_blocks
