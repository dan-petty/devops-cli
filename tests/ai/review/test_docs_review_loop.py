"""The review loop's documents name only metrics, commands and paths the code has (#952).

`docs/SELF_IMPROVEMENT.md` once listed five review metrics no code sends, and the knowledge base
taught `devops review` options and subcommands that do not exist, so an agent following either
measured nothing or ran a command that fails.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cache
from pathlib import Path, PurePosixPath

from devops_cli.ai.review.exporter import export_invalidated_feedback
from devops_cli.config.constants import CONST_FEEDBACK_DATASET_NAME
from devops_cli.config.defaults import DEFAULT_DATA_DIR, DEFAULT_FEEDBACK_DATASET_PATH
from devops_cli.core.command_resolver import (
    ArgvToken,
    CommandReferenceFinding,
    resolve_devops_argv,
)
from devops_cli.telemetry.instruments import INSTRUMENTS
from tests.support.markdown_examples import code_snippets, devops_commands, shell_words
from tests.support.paths import REPO_ROOT

_SELF_IMPROVEMENT = REPO_ROOT / "docs" / "SELF_IMPROVEMENT.md"
# The documents that are not checked, each for a reason:
# - docs/agent/: the archive records the phases before the change folders as they were, and no
#   item edits it;
# - docs/CLI_REFERENCE.md and docs/commands/: `devops docs generate` renders them from the Typer
#   app itself, and `devops docs check` keeps them equal to a fresh render.
_UNCHECKED = (
    Path("docs/agent"),
    Path("docs/CLI_REFERENCE.md"),
    Path("docs/commands"),
)


def _documents() -> list[Path]:
    """AGENTS.md, the hand-written pages under docs/, and the knowledge base."""
    pages = [
        *sorted((REPO_ROOT / "docs").rglob("*.md")),
        *sorted((REPO_ROOT / "src/devops_cli/ai/knowledge_base").rglob("*.md")),
    ]
    return [
        REPO_ROOT / "AGENTS.md",
        *(
            p
            for p in pages
            if not any(p.relative_to(REPO_ROOT).is_relative_to(u) for u in _UNCHECKED)
        ),
    ]


def _is_review_command(argv: list[ArgvToken]) -> bool:
    return argv[:1] == ["review"] or argv[:2] in (["ai", "review"], ["ai", "runs"])


def _may_show_a_review_command(path: Path) -> bool:
    """Whether a document can show a `devops review` or `devops ai runs` command, whose words
    follow one another across any whitespace or line continuation. Only such a document is
    parsed."""
    words = " ".join(path.read_text(encoding="utf-8").replace("\\\n", " ").split())
    return "devops review" in words or "devops ai review" in words or "devops ai runs" in words


def _review_examples(paths: Iterable[Path]) -> dict[str, list[ArgvToken]]:
    """Each `devops review`, `devops ai review` and `devops ai runs` command the documents show,
    by where it is."""
    return {
        f"{path.name}:{line}: devops {' '.join(map(str, argv))}": argv
        for path in paths
        if _may_show_a_review_command(path)
        for snippet in code_snippets(path)
        for line, argv in devops_commands(snippet)
        if _is_review_command(argv)
    }


@cache
def _resolved(argv: tuple[ArgvToken, ...]) -> CommandReferenceFinding | None:
    """The token the Typer app refuses in `argv`; the documents repeat commands, so each distinct
    one is parsed once."""
    return resolve_devops_argv(argv)


def _unparsed(examples: dict[str, list[ArgvToken]]) -> list[str]:
    """Each example the Typer app refuses, with the token it refused."""
    return sorted(
        f"{where}: {finding.describe()}"
        for where, argv in examples.items()
        if (finding := _resolved(tuple(argv))) is not None
    )


def _dataset_paths(paths: Iterable[Path]) -> dict[str, str]:
    """Each path the documents' code names for the feedback dataset, by where it is.

    The value of an option or an environment assignment (`--output=<path>`) counts as the path.
    """
    return {
        f"{path.name}:{snippet.line}: {word}": word.rpartition("=")[2]
        for path in paths
        if CONST_FEEDBACK_DATASET_NAME in path.read_text(encoding="utf-8")
        for snippet in code_snippets(path)
        for line in snippet.text.splitlines()
        for word in shell_words(line)
        if PurePosixPath(word.rpartition("=")[2]).name == CONST_FEEDBACK_DATASET_NAME
    }


def test_every_metric_self_improvement_names_is_one_devops_cli_sends() -> None:
    """A metric name in SELF_IMPROVEMENT is a registered instrument.
    Section 4 once listed `devops_cli_review_sessions_total` and four more metrics nothing sends."""
    sent = {i.name for i in INSTRUMENTS}
    namespace = "devops_cli_"
    named = {s.text for s in code_snippets(_SELF_IMPROVEMENT) if s.text.startswith(namespace)}
    assert (sorted(named - sent), bool(named)) == ([], True)


def test_every_devops_review_example_in_the_documents_parses() -> None:
    """Each `devops review` example in AGENTS.md, docs/ and the knowledge base parses with the
    Typer app. The knowledge base taught `devops ai review patch` and `--provider`, which do not
    exist."""
    examples = _review_examples(_documents())
    assert (_unparsed(examples), len(examples) > 50) == ([], True)


def test_every_feedback_dataset_path_the_documents_name_is_where_the_exporter_writes(
    isolate_data_dir: Path,
) -> None:
    """The exporter appends to `feedback_dataset.jsonl` in the data directory, `.data` unless
    `DEVOPS_CLI_DATA_DIR` moves it, and every path the documents name for the dataset is that
    one."""
    _, written = export_invalidated_feedback(workspace_root=isolate_data_dir)
    named = _dataset_paths(_documents())
    allowed = {CONST_FEEDBACK_DATASET_NAME, DEFAULT_FEEDBACK_DATASET_PATH.as_posix()}
    wrong = sorted(where for where, path in named.items() if path not in allowed)
    expected = isolate_data_dir / DEFAULT_FEEDBACK_DATASET_PATH.relative_to(DEFAULT_DATA_DIR)
    assert (written, wrong, bool(named)) == (expected, [], True)


def test_the_checks_catch_a_wrong_example_and_a_wrong_dataset_path(tmp_path: Path) -> None:
    """Negative control: the forms the documents carried before #949 and #950, a positional
    finding index and the dataset under `.data/reviews/`, are caught, in a fence and a span. A
    command that a shell operator touches (`stats;`, `stats|head`) ends at the operator, so it is
    not reported."""
    page = tmp_path / "page.md"
    page.write_text(
        "Judge it with `devops review verify 20260910-143644 3 --status VERIFIED`.\n\n"
        "Count them with `devops review stats; echo done`.\n\n"
        "- Then export:\n\n"
        "  ```bash\n"
        "  devops review stats|head\n"
        "  devops review export-feedback --status ALL \\\n"
        "    --output .data/reviews/feedback_dataset.jsonl\n"
        "  ```\n",
        encoding="utf-8",
    )
    examples = _review_examples([page])
    unparsed = _unparsed(examples)
    stats = [argv for argv in examples.values() if argv[1:2] == ["stats"]]
    assert (
        len(unparsed),
        "'3'" in unparsed[0],
        stats,
        list(_dataset_paths([page]).values()),
    ) == (
        1,
        True,
        [["review", "stats"], ["review", "stats"]],
        [".data/reviews/feedback_dataset.jsonl"],
    )


_ARM_PROTOCOL_PHRASES = (
    "### Prompt Benchmarking",
    "#### Group-analysis arm comparison (#4831)",
    "A/A",
    "arm G",
    "producer grounding",
    "arm L",
    "#4830",
    "k = 3",
    "DEVOPS_CLI_CONFIG",
    "not model-pinned",
    "devops ai runs baseline set",
    "devops ai runs compare",
    "G10 accept rate",
    "mypy",
    "semgrep",
    "no producer drops",
    "10 %",
    "deletes that arm's section",
)


def _arm_protocol_section(text: str) -> str:
    """Extract the `#### Group-analysis arm comparison` subsection under Prompt Benchmarking."""
    marker = "#### Group-analysis arm comparison (#4831)"
    bench = "### Prompt Benchmarking"
    if bench not in text or marker not in text:
        return ""
    after_bench = text.split(bench, 1)[1].split("\n### ", 1)[0]
    if marker not in after_bench:
        return ""
    return marker + after_bench.split(marker, 1)[1].split("\n#### ", 1)[0]


def _missing_arm_protocol_phrases(document_text: str) -> list[str]:
    section = _arm_protocol_section(document_text)
    if not section:
        return [phrase for phrase in _ARM_PROTOCOL_PHRASES if phrase not in document_text]
    return [
        phrase
        for phrase in _ARM_PROTOCOL_PHRASES
        if phrase not in section and phrase != "### Prompt Benchmarking"
    ]


def test_group_analysis_arm_comparison_protocol_is_documented() -> None:
    document = _SELF_IMPROVEMENT.read_text(encoding="utf-8")
    section = _arm_protocol_section(document)
    missing = _missing_arm_protocol_phrases(document)
    assert section != ""
    assert missing == []
    assert "devops ai runs baseline compare" not in section


def test_group_analysis_arm_protocol_check_flags_missing_threshold_and_bad_command(
    tmp_path: Path,
) -> None:
    document = _SELF_IMPROVEMENT.read_text(encoding="utf-8")
    removed = document.replace("10 %", "X %")
    assert "10 %" in _missing_arm_protocol_phrases(removed)

    bad_page = tmp_path / "bad.md"
    bad_page.write_text(
        "Compare arms with `devops ai runs baseline compare run-b`.\n", encoding="utf-8"
    )
    unparsed = _unparsed(_review_examples([bad_page]))
    assert len(unparsed) == 1
    assert "baseline" in unparsed[0] or "compare" in unparsed[0]
