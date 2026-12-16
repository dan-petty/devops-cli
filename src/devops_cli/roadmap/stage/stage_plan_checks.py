"""The checks of the text of a plan of the stage Job (#10317, #10318, #10319, #10321).

`openspec validate` judges the form of a change, not what it says. `publish` reads the text of the
plan files with these checks, and each reads a line that the stage prompt asks the agent to write:

- A premise that the plan finds false returns the item with that line, and opens no pull request.
- An issue or a pull request that the plan cites is read from GitHub once. Work that did not merge
  needs a statement that it is closed, and a closed issue is no open tracker.
- A plan that parses the output of an outside tool names its sample in a `Sample source:` line.
- A plan of an alert issue names the cause that it fixes in a `Cause:` line.

`prepare` reads the merged changes that name the alert of the issue (`alert_facts`). It reads no
live alert: the stage pod has no path to the Alertmanager.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final

from pydantic import AwareDatetime, BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES,
    CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS,
)
from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.stage.stage_change import safe_text
from devops_cli.roadmap.stage.stage_github_snapshot import referenced_issue_numbers
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient, IssueView

_PLAN_TEXT_FILES: Final[tuple[str, ...]] = ("proposal.md", "design.md", "tasks.md")
_GIT_OPERATION: Final[str] = "roadmap.stage.alert"

# The start of a line: a list marker, a quote or an emphasis before its first word.
_LEAD: Final[str] = r"^[\s>*_-]*"
_HEADING: Final[re.Pattern[str]] = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
# A line of the Feasibility section that finds the premise false.
_FALSE_PREMISE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}premise(?:\s+is)?\s*:?[*_]*\s+false\b"
    r"|\bpremise(?:\s+of\s+(?:the|this)\s+issue)?\s+is\s+(?:false|wrong)\b"
    r"|\balert(?:\s+of\s+(?:the|this)\s+issue)?\s+"
    r"(?:no\s+longer\s+exists|(?:is|was|has\s+been)\s+replaced)\b",
    re.IGNORECASE,
)

# The reasons of a closed issue that say that its work did not happen.
_NOT_DONE: Final[frozenset[str]] = frozenset({"not_planned", "duplicate"})
# The words that say that a cited item is closed: for work that did not merge, and for a closed
# issue that a line calls the tracker.
_DEAD_WORDS: Final[str] = r"closed|unmerged|not planned|superseded"
_DONE_WORDS: Final[str] = r"closed|completed|merged"

# A command that asks a tool for machine output, the programs whose output the project owns, and
# the words of a line that says that the code reads that output.
_MACHINE_OUTPUT: Final[re.Pattern[str]] = re.compile(
    r"(?:--format|--output|--output-format|\s-o)[ =](?:stream-)?jsonl?\b"
)
_CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"`([^`\n]+)`")
_OWN_PROGRAMS: Final[frozenset[str]] = frozenset({"devops", "openspec"})
_RUNNERS: Final[frozenset[str]] = frozenset({"$", "uv", "run"})
_PARSES: Final[re.Pattern[str]] = re.compile(r"\b(?:pars|decod|fixture)\w*", re.IGNORECASE)
# The lines of a plan that run a command and do not say what the code reads.
_COMMAND_LINE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}(?:Verification|Pending an? \w+)\b", re.IGNORECASE
)
_SAMPLE_SOURCE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}Sample source\b[^:\n]*:[*_]*\s*(\S.*)$", re.IGNORECASE | re.MULTILINE
)
_LINK: Final[re.Pattern[str]] = re.compile(r"https?://\S+")

# The label `alertname` of an incident issue, and the marker that the incident row writes.
_INCIDENT_MARKER: Final[str] = "<!-- devops-incident-class"
_ALERT_NAME: Final[re.Pattern[str]] = re.compile(r"'alertname':\s*'([A-Za-z_]\w*)'")
_CAUSE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}Cause\b[*_]*\s*:[*_]*\s*(?!(?:unknown|none|not known|n/a)\b)\S",
    re.IGNORECASE | re.MULTILINE,
)


class AlertFacts(BaseModel):
    """What `prepare` knows of the alert of an incident issue: its name, the time the issue was
    filed, and the merged changes of the default branch that name it since then."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    filed: AwareDatetime | None = None
    changes: tuple[str, ...] = ()


def alert_name(body: str) -> str | None:
    """The alert of the incident issue whose text is `body`, or None for another issue."""
    if _INCIDENT_MARKER not in body:
        return None
    found = _ALERT_NAME.search(body)
    return found.group(1) if found else None


def alert_facts(
    client: GitHubClient, clone: Path, sha: str, *, repo: str, number: int, name: str
) -> AlertFacts:
    """The facts of alert `name` of item `number`: the filing time from GitHub, and each commit of
    `sha` since then whose message names the alert. A squash commit takes the body of its pull
    request, so these are the merged pull requests that name it."""
    filed = client.get_issue(repo, number).created_at
    since = [] if filed is None else [f"--since={filed.isoformat()}"]
    listed = git(
        clone,
        "log",
        sha,
        *since,
        "--fixed-strings",
        f"--grep={name}",
        f"--max-count={CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES}",
        "--format=%h %as %s",
        operation=_GIT_OPERATION,
    )
    return AlertFacts(name=name, filed=filed, changes=tuple(listed.splitlines()))


def _plan_texts(files: Mapping[str, str]) -> dict[str, str]:
    """The text of the proposal, the design and the tasks of the change, by file name."""
    return {
        name: text
        for path, text in sorted(files.items())
        if (name := PurePosixPath(path).name) in _PLAN_TEXT_FILES
    }


def _section_lines(text: str, title: str) -> Iterator[str]:
    """The lines of each section of `text` whose heading is `title`, with its subsections."""
    depth = 0
    for line in text.splitlines():
        heading = _HEADING.match(line)
        if heading is None:
            if depth:
                yield line
            continue
        level = len(heading.group(1))
        if heading.group(2).casefold() == title.casefold():
            depth = level
        elif level <= depth:
            depth = 0


def false_premise(files: Mapping[str, str]) -> tuple[str, ...]:
    """The lines of the Feasibility section of the proposal that find the premise false, masked,
    each on one line and safe for a comment. Empty when the plan finds no such thing."""
    proposal = _plan_texts(files).get("proposal.md", "")
    found = (
        safe_text(mask_secrets(line.strip().removeprefix("- ")))
        for line in _section_lines(proposal, "Feasibility")
        if _FALSE_PREMISE.search(line)
    )
    return tuple(line[:CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS] for line in found)


def _says(text: str, number: int, words: str) -> bool:
    """Whether a clause of `text` says one of `words` of `#<number>`."""
    after = rf"#{number}\b[^.;#\n]{{0,40}}?(?<!not )\b(?:{words})\b"
    before = rf"(?<!not )\b(?:{words})\b[^.;#\n]{{0,30}}?#{number}\b"
    return re.search(f"{after}|{before}", text, re.IGNORECASE) is not None


def _calls_tracker(text: str, number: int) -> bool:
    """Whether `text` calls `#<number>` the item that tracks or records a thing."""
    after = rf"#{number}\b[^.;#\n]{{0,30}}?\b(?:tracks|records (?:the|it))\b"
    before = rf"\b(?:tracked (?:in|by)|tracker|follow-up(?: issue)?)(?: is|:)?\s+#{number}\b"
    return re.search(f"{after}|{before}", text, re.IGNORECASE) is not None


def _citation_finding(text: str, found: IssueView) -> str | None:
    """The finding of the citations of `found` in the plan text `text`, or None."""
    if found.state != "closed":
        return None
    number = found.number
    unmerged = found.is_pull_request and found.merged_at is None
    if unmerged or (not found.is_pull_request and found.state_reason in _NOT_DONE):
        if _says(text, number, _DEAD_WORDS):
            return None
        state = "a pull request closed with no merge" if unmerged else "closed as not done"
        return MESSAGES.roadmap.stage_plan_cites_dead.format(number=number, state=state)
    if _calls_tracker(text, number) and not _says(text, number, _DONE_WORDS):
        return MESSAGES.roadmap.stage_plan_cites_closed_tracker.format(number=number)
    return None


def citation_findings(
    files: Mapping[str, str], *, item: int, read: Callable[[int], IssueView]
) -> list[str]:
    """The findings of the issues and pull requests that the plan of item `item` cites, with one
    `read` for each cited number. A number that names nothing gives no finding. A failed read
    raises as `read` does."""
    text = "\n".join(_plan_texts(files).values())
    findings: list[str] = []
    for number in referenced_issue_numbers(text, exclude=item):
        try:
            found = read(number)
        except GitHubNotFoundError:
            continue
        if finding := _citation_finding(text, found):
            findings.append(finding)
    return findings


def _program(command: str) -> str:
    """The program that `command` runs, past `$`, `uv run` and the variables before it."""
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    for word in words:
        if word not in _RUNNERS and "=" not in word:
            return word
    return ""


def _is_outside(command: str) -> bool:
    """Whether `command` asks a tool that the project does not own for machine output. A span
    that starts with an option names no tool."""
    program = _program(command)
    named = bool(program) and not program.startswith("-") and program not in _OWN_PROGRAMS
    return named and _MACHINE_OUTPUT.search(command) is not None


def _parsed_command(text: str) -> str | None:
    """The first command of an outside tool in `text` whose output the same paragraph says that
    the code reads, on a line that is no verification and no step after the merge."""
    commands = (
        str(command)
        for line in text.splitlines()
        if not _COMMAND_LINE.match(line) and _PARSES.search(line)
        for command in _CODE_SPAN.findall(line)
    )
    return next(filter(_is_outside, commands), None)


def _is_sample(source: str) -> bool:
    """Whether `source` is a link or a capture command. A test of the repository is neither."""
    if _LINK.search(source):
        return True
    return any(
        " " in command.strip() and "tests/" not in command for command in _CODE_SPAN.findall(source)
    )


def sample_findings(files: Mapping[str, str]) -> list[str]:
    """The findings of the sample of the outside output that the plan parses (#10321)."""
    text = "\n".join(_plan_texts(files).values())
    sources = _SAMPLE_SOURCE.findall(text)
    findings = [
        MESSAGES.roadmap.stage_plan_sample_refused.format(source=safe_text(mask_secrets(source)))
        for source in sources
        if not _is_sample(source)
    ]
    command = _parsed_command(text)
    if command is not None and not sources:
        findings.append(
            MESSAGES.roadmap.stage_plan_sample_missing.format(command=mask_secrets(command))
        )
    return findings


def cause_findings(files: Mapping[str, str], body: str) -> list[str]:
    """The finding of a plan of an alert issue, whose text is `body`, that names no cause."""
    name = alert_name(body)
    if name is None or any(_CAUSE.search(text) for text in _plan_texts(files).values()):
        return []
    return [MESSAGES.roadmap.stage_plan_no_cause.format(alert=name)]


__all__ = [
    "AlertFacts",
    "alert_facts",
    "alert_name",
    "cause_findings",
    "citation_findings",
    "false_premise",
    "sample_findings",
]
