"""Find a delivered issue that a living document still names as pending (#4912).

A pull request that adds the archived change folder of issue N delivers N (#8320). A hand-written
or generated document, or an ADR in force, that names N in a sentence with a pending cue is then
wrong, which breaks the rule that a pull request repairs the documents that its change makes wrong.
The check reads the paths of the archived change folders that the branch adds, and the text of the
documents. It sends no request to GitHub.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_DOCS_CLASS_GENERATED,
    CONST_GIT_CLI,
    CONST_GIT_MAIN_BRANCH,
    CONST_GIT_REMOTE_ORIGIN,
    CONST_OPENSPEC_ARCHIVED_FOLDER_RE,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_ADR_DIRECTORY,
)
from devops_cli.core.process import run_subprocess
from devops_cli.docs.adr_records import read_record_texts
from devops_cli.docs.defects import RULE_STALE_ISSUE_CUE, DocDefect
from devops_cli.docs.inventory import documents_of_class, hand_written_documents
from devops_cli.exceptions import GitOperationError
from devops_cli.git.worktree_inventory import git_message
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.adr import adr_of
from devops_cli.roadmap.planned import folders_by_issue
from devops_cli.roadmap.step_files import section_text
from devops_cli.security.sanitizer import mask_secrets

# The cues that say an issue is still open. A cue with `{issue}` counts only next to that number.
# The list holds no wider word, such as `pending` or `open`, because ordinary prose uses them.
STALE_ISSUE_PENDING_CUES: Final[tuple[str, ...]] = (
    r"\bnot yet\b",
    r"\bonce\b",
    r"\buntil\b",
    r"\bnot implemented\b",
    r"\btracked in #{issue}\b",
    r"\bawaits #{issue}\b",
    r"\bwaits for #{issue}\b",
)
_ARCHIVED_FOLDER: Final = re.compile(CONST_OPENSPEC_ARCHIVED_FOLDER_RE)
_ISSUE_REFERENCE: Final = re.compile(r"#(\d+)\b")
_ISSUE_PLACEHOLDER: Final = "{issue}"
_SENTENCE_BOUNDARY: Final = re.compile(r"(?<=[.!?])\s+(?=[^a-z\s])")


def _delivered_issues(added_paths: Iterable[str]) -> set[int]:
    """The issue numbers of the archived change folders that the added paths name."""
    listing = "\n".join(added_paths)
    return set(folders_by_issue(listing, _ARCHIVED_FOLDER))


def _matching_cue(sentence: str, issue: int) -> str | None:
    """Return the first pending cue that `sentence` matches for `issue`, or `None`."""
    for cue in STALE_ISSUE_PENDING_CUES:
        pattern = cue.replace(_ISSUE_PLACEHOLDER, str(issue))
        if re.search(pattern, sentence, re.IGNORECASE) is not None:
            return pattern.replace(r"\b", "")
    return None


def _stale_lines(text: str, delivered: set[int]) -> list[tuple[int, int, str]]:
    """Line number, issue number, and matched cue for each stale sentence in `text`."""
    found: list[tuple[int, int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for sentence in _SENTENCE_BOUNDARY.split(line):
            named = dict.fromkeys(int(m.group(1)) for m in _ISSUE_REFERENCE.finditer(sentence))
            for issue in named:
                if issue not in delivered:
                    continue
                cue = _matching_cue(sentence, issue)
                if cue is not None:
                    found.append((number, issue, cue))
    return found


def _adr_paths_in_force(root_dir: Path) -> list[Path]:
    """The ADRs of `docs/adr/` that are in force."""
    directory = root_dir / CONST_ROADMAP_ADR_DIRECTORY
    in_force: list[Path] = []
    for name, text in read_record_texts(directory).items():
        adr = adr_of(name, text)
        if adr is not None and adr.in_force:
            in_force.append(directory / name)
    return in_force


def _scanned_documents(root_dir: Path) -> list[Path]:
    """The documents that the check reads: the hand-written and generated documents and the ADRs
    in force. A record, a prompt and a tool-owned document name issues on purpose."""
    return sorted(
        {
            *hand_written_documents(root_dir),
            *documents_of_class(root_dir, CONST_DOCS_CLASS_GENERATED),
            *_adr_paths_in_force(root_dir),
        }
    )


def _adr_history_recorded_issues(text: str, delivered: set[int]) -> set[int]:
    """Delivered issues recorded in an ADR's `Status History` section without a pending cue."""
    history = section_text(text, frozenset({"status history"}))
    if not history:
        return set()
    cited = {int(match.group(1)) for match in _ISSUE_REFERENCE.finditer(history)}
    cued_in_history = {issue for _, issue, _ in _stale_lines(history, delivered)}
    return (cited & delivered) - cued_in_history


def check_stale_issue_cues(root_dir: Path, added_paths: Iterable[str]) -> list[DocDefect]:
    """One `<path>:<line>: #<issue> with "<cue>"` defect per stale sentence of a scanned document.

    A branch that adds no change folder gives no findings and reads no document.
    """
    delivered = _delivered_issues(added_paths)
    if not delivered:
        return []
    adr_in_force = set(_adr_paths_in_force(root_dir))
    findings: list[DocDefect] = []
    for path in _scanned_documents(root_dir):
        if not path.is_file():
            continue
        relative = path.relative_to(root_dir).as_posix()
        text = path.read_text(encoding="utf-8")
        # Accepted ADRs freeze their body by hash; Status History records delivered facts.
        target_issues = (
            delivered - _adr_history_recorded_issues(text, delivered)
            if path in adr_in_force
            else delivered
        )
        findings.extend(
            DocDefect(
                path=relative,
                line=line,
                rule=RULE_STALE_ISSUE_CUE,
                message=f'{relative}:{line}: #{issue} with "{cue}"',
            )
            for line, issue, cue in _stale_lines(text, target_issues)
        )
    return findings


def added_change_folder_paths(root: Path) -> list[str]:
    """The paths that the branch adds or moves under `openspec/changes/`, from one local
    `git diff` against `origin/main`. The call sends no request to GitHub and fetches nothing, so
    a failed diff raises `GitOperationError` with the reason of git."""
    base = f"{CONST_GIT_REMOTE_ORIGIN}/{CONST_GIT_MAIN_BRANCH}...HEAD"
    command = [
        CONST_GIT_CLI,
        "-C",
        str(root),
        "diff",
        "--name-only",
        "--diff-filter=AR",
        base,
        "--",
        CONST_OPENSPEC_CHANGES_DIR,
    ]
    proc = run_subprocess(command, check=False, local_read=True)
    if proc.returncode != 0:
        raise GitOperationError(
            MESSAGES.roadmap.git_failed.format(
                command="diff", reason=mask_secrets(git_message(proc))
            )
        )
    return [line for line in str(proc.stdout or "").splitlines() if line]
