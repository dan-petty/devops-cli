"""`docs/CLUSTER.md` states which GitHub requests count as `other` (#11663)."""

from __future__ import annotations

from pathlib import Path

CLUSTER_DOC = Path(__file__).resolve().parents[2] / "docs" / "CLUSTER.md"

COMMANDS = (
    "devops roadmap metrics",
    "devops roadmap brain daily",
    "devops roadmap brain weekly",
    "devops roadmap eval funnel",
    "devops repos onboard",
    "devops research sweep",
    "devops mcp serve",
    "devops serve",
)


def _request_counter_paragraph() -> str:
    for paragraph in CLUSTER_DOC.read_text(encoding="utf-8").split("\n\n"):
        if "devops_cli_github_requests_total" in paragraph and "counts as `other`" in paragraph:
            return paragraph
    raise AssertionError(
        "docs/CLUSTER.md holds no paragraph about the requests that count as other"
    )


def test_the_paragraph_names_the_requests_that_count_as_other() -> None:
    paragraph = _request_counter_paragraph()

    assert (
        "A request counts as `other` for a label when the process that sends it enters no scope "
        "that names that label"
    ) in paragraph
    for command in COMMANDS:
        assert f"`{command}`" in paragraph, command
