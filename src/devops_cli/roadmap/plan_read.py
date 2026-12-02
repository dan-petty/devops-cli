"""The plan reader (#3201): the change folder that the stage job wrote, read back as a
`StageProposal`.

`render_change` writes `proposal.md`, `design.md`, `tasks.md`, `.openspec.yaml` and one spec delta
for each capability. `read_change` reverses that writer, so that the gates read a plan pull request
with the same inputs as the reply of the model. The reader refuses a file that it cannot parse with
`PlanReadError`, and the plan check reports that file and goes on.

Write, then read, keeps each fact that the files hold (#5205). `FIELDS_NOT_IN_FILES` names the
fields that no file holds, and `file_facts` gives a proposal as the reader gives it back: those
fields at the values of the reader, only the references that the plan keeps unchanged (the writer
writes no other), the specs in the order of their paths, the created paths in the order of the
changed paths, and each documents task in the form that the writer renders.

The `Kind:` line of a group sets its kind. A plan that the stage job wrote before that line existed
has none, and a hand-written plan of that time may name a word that is no kind, such as
`Kind: documentation.`. For such a group the reader infers the kind from the tasks: a group whose
first task fails on the base is a `behavior` group when it changes a path under `src/`, else a
`manifest` group, and each other group is an `other` group. This inference is for old plans only.
The item `refactor(roadmap): end the kind inference of the plan reader` ends it: a form edit of
`plan_rewrite` writes the `Kind:` line into each old plan, and the reader then refuses a group with
no kind.

The `Adds:` line of a group names each identifier that the group adds, each in a code span, and the
reader sets the `adds` field from it (#3453). The reader refuses a line that names an identifier
outside a code span, or that holds no code span, because a name that no field holds is lost in the
comparison of the plan with the files. A `manifest` group and an `other` group add no identifier,
so the model refuses an `adds` value on them.

The reader also reads `## Weakened checks` of `proposal.md` (#3490). `recorded_tests` gives the
tests that its entries name, and `merged_recorded_tests` gives them for the plan at one commit. The
step guard trusts only the plan on the default branch: a person merged that text, so the record
holds what the owner allows under rule 5 of `AGENTS.md`.

The reader keeps the cost mark and the line estimate of a plan (#5217). It reads the builds-own
sentence at the end of `## Existing Tool Considered` and removes it from `existing_tool`, and it
reads the `New lines:` line of a group into `creates_lines`. A created path with no entry gets the
value 1, so a plan that the stage job wrote before that line still reads.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ValidationError

from devops_cli.config.constants import (
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_OPENSPEC_SPECS_DIR,
    CONST_ROADMAP_READ_BACK_TEXT_BEFORE_CHARS,
    CONST_ROADMAP_READ_BACK_VALUE_MAX_CHARS,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.stage.stage_change import (
    REGENERATE_DOCUMENTS,
    GroupKind,
    StageDecision,
    StageGroup,
    StageProposal,
    StageReference,
    StageRejection,
    StageRemoval,
    StageRename,
    StageRequirement,
    StageScenario,
    StageSpec,
    WeakenedCheck,
    changes_source,
    document_work,
    regenerates_documents,
)
from devops_cli.roadmap.stage.stage_criteria import StageCriterion
from devops_cli.roadmap.stage.stage_specs import BaseSpec, read_spec
from devops_cli.roadmap.step_files import (
    FAILS_ON_BASE,
    KIND_LINE,
    TaskGroup,
    adds_problem,
    parse_task_groups,
)
from devops_cli.roadmap.verification_command import shown, verification_problem
from devops_cli.security.sanitizer import mask_secrets

_CHANGE_FILE: Final[str] = "/.openspec.yaml"
# A capability is flat, `<name>`, or nested, `<area>/<name>`, as `openspec list --specs` finds it.
_CAPABILITY: Final[str] = r"(?P<capability>[^/]+(?:/[^/]+)*)"
_SPEC_FILE: Final[re.Pattern[str]] = re.compile(
    rf"^{CONST_OPENSPEC_SPECS_DIR}/{_CAPABILITY}/spec\.md$"
)
_PROPOSAL: Final[str] = "proposal.md"
_DESIGN: Final[str] = "design.md"
_TASKS: Final[str] = "tasks.md"
_SPEC: Final[re.Pattern[str]] = re.compile(rf"^(?P<root>.*?)/specs/{_CAPABILITY}/spec\.md$")
_HEADING: Final[re.Pattern[str]] = re.compile(r"^## (?P<title>.+?)[ \t]*$", re.M)
_REQUIREMENT: Final[re.Pattern[str]] = re.compile(r"^### Requirement: (?P<name>.+?)[ \t]*$", re.M)
_SCENARIO: Final[re.Pattern[str]] = re.compile(r"^#### Scenario: (?P<name>.+?)[ \t]*$", re.M)
_WHEN: Final[re.Pattern[str]] = re.compile(r"^- \*\*WHEN\*\* (?P<text>.+?)[ \t]*$", re.M)
_THEN: Final[re.Pattern[str]] = re.compile(r"^- \*\*THEN\*\* (?P<text>.+?)[ \t]*$", re.M)
# A line of `## RENAMED Requirements` in the pattern of OpenSpec 1.17.0 (`requirement-blocks.js`):
# any list marker or none, and the header in a code span or bare (#5340).
_RENAME_LINE: Final[re.Pattern[str]] = re.compile(
    r"^\s*[-*+]?\s*(?P<side>FROM|TO):\s*`?###\s*Requirement:\s*(?P<name>.+?)`?\s*$"
)
_REASON_MARK: Final[str] = "**Reason**:"
_MIGRATION_MARK: Final[str] = "**Migration**:"
_TASK_LINE: Final[re.Pattern[str]] = re.compile(r"^\[[ xX]\] (?P<number>\d+\.\d+) (?P<text>.*)$")
_INLINE_VERIFY: Final[re.Pattern[str]] = re.compile(
    r"(?:,\s*and\s+)?[Vv]erify that `(?P<command>[^`]+)` (?P<suffix>fails on the base|passes)\s*$"
)
_READS: Final[re.Pattern[str]] = re.compile(
    r"Reads: (?P<reads>.*?)\. Changes: (?P<changes>.*)\.$", re.M
)
_CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"`(?P<text>[^`]+)`")
_NEW_MARK: Final[str] = MESSAGES.roadmap.stage_group_new
_NEW_LINES_MARK: Final[str] = MESSAGES.roadmap.stage_group_new_lines.split("{")[0]
_NEW_LINES_LINE: Final[re.Pattern[str]] = re.compile(
    rf"^{re.escape(_NEW_LINES_MARK)}(?P<lines>.*)$", re.M
)
_NEW_LINES_ENTRY: Final[re.Pattern[str]] = re.compile(r"`(?P<path>[^`]+)` (?P<lines>\d+)")
_BUILDS_OWN: Final[str] = MESSAGES.roadmap.stage_builds_own
_PROCESS_MARK: Final[str] = MESSAGES.roadmap.stage_task_process.format(work="", process="").split(
    "{"
)[0]
_DOCUMENTS_MARK: Final[str] = MESSAGES.roadmap.stage_task_regenerate.format(
    command=REGENERATE_DOCUMENTS
)
_CRITERIA_TITLE: Final[str] = MESSAGES.roadmap.stage_criteria_title
_WEAKENED_TITLE: Final[str] = MESSAGES.roadmap.stage_weakened_checks_title
_WEAKENED_ENTRY: Final[re.Pattern[str]] = re.compile(
    re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>.+?)", re.escape(MESSAGES.roadmap.stage_weakened_entry))
)
_RECORDED_TEST: Final[re.Pattern[str]] = re.compile(r"[\w./-]+\.py::\w+(?:\.\w+)*")
_PENDING_PREFIX: Final[str] = "Pending person: "
_KINDS: Final[frozenset[str]] = frozenset(kind.value for kind in GroupKind)
_REFERENCES_TITLE: Final[str] = "Unchanged references"
# A line of `## Unchanged references`, as the writer renders it: `- `<path>` (<kind>): <reason>`.
_REFERENCE: Final[re.Pattern[str]] = re.compile(
    r"^`(?P<path>[^`]+)` \((?P<kind>.*?)\): (?P<reason>.+)$"
)
# The summary that the reader gives: no file holds it. The body text is the whole `why`, as the
# reply schema holds no limit on its length (#6319).
_READ_SUMMARY: Final[str] = "Read the plan of the change folder"
# The fields of a `StageProposal` that no file of the change folder holds. The reader gives each a
# fixed value or a value of another field, and `file_facts` sets them to that value. A person writes
# `## Weakened checks` by hand (#3490), and the writer writes no such section. The files hold the
# builds-own mark and the line estimate of each group since #5217.
FIELDS_NOT_IN_FILES: Final[frozenset[str]] = frozenset(
    {"summary", "pull_request_body", "weakened_checks"}
)


class PlanReadError(ValueError):
    """A file of a change folder that the plan reader cannot parse."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(reason)
        self.path = path
        self.reason = reason


@dataclass(frozen=True)
class GroupFiles:
    """The paths of the `Reads: ... Changes: ...` line of a group: `creates` are the changed paths
    that the line marks `(new)`."""

    reads: list[str]
    changes: list[str]
    creates: list[str]


def _section(text: str, title: str) -> str:
    """The body of the `## <title>` section, up to the next `##` heading."""
    heading = re.search(rf"^## {re.escape(title)}[ \t]*$", text, re.M)
    if heading is None:
        return ""
    following = _HEADING.search(text, heading.end())
    end = following.start() if following is not None else len(text)
    return text[heading.end() : end].strip()


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _bullets(text: str) -> list[str]:
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def _named_bullets(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for line in _bullets(text):
        if line.startswith("**") and "**: " in line:
            name, _, reason = line.partition("**: ")
            found.append((name.removeprefix("**").strip(), reason.strip()))
        elif ": " in line:
            name, _, reason = line.partition(": ")
            found.append((name.strip(), reason.strip()))
    return found


def _header(files: Mapping[str, str]) -> str:
    roots = {path[: -len(_CHANGE_FILE)] for path in files if path.endswith(_CHANGE_FILE)}
    if len(roots) != 1:
        reason = MESSAGES.roadmap.plan_read_missing_file.format(name=_CHANGE_FILE)
        raise PlanReadError(_CHANGE_FILE, reason)
    root = roots.pop()
    for name in (_PROPOSAL, _DESIGN, _TASKS):
        path = f"{root}/{name}"
        if path not in files:
            reason = MESSAGES.roadmap.plan_read_missing_file.format(name=name)
            raise PlanReadError(path, reason)
    return root


def _skip_specs(text: str) -> bool:
    return any(line.strip() == "skip_specs: true" for line in text.splitlines())


def _requirement_block(path: str, name: str, body: str) -> StageRequirement:
    scenarios: list[StageScenario] = []
    for match in _SCENARIO.finditer(body):
        following = _SCENARIO.search(body, match.end())
        end = following.start() if following is not None else len(body)
        block = body[match.end() : end]
        when = _WHEN.search(block)
        then = _THEN.search(block)
        if when is None or then is None:
            raise PlanReadError(path, MESSAGES.roadmap.plan_read_bad_requirement.format(path=path))
        scenarios.append(
            StageScenario(
                name=match["name"].strip(), when=when["text"].strip(), then=then["text"].strip()
            )
        )
    if not scenarios:
        raise PlanReadError(path, MESSAGES.roadmap.plan_read_bad_requirement.format(path=path))
    statement = _SCENARIO.split(body, maxsplit=1)[0]
    return StageRequirement(name=name, text=_one_line(statement), scenarios=scenarios)


def _requirements(text: str, path: str) -> list[StageRequirement]:
    found: list[StageRequirement] = []
    matches = list(_REQUIREMENT.finditer(text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        found.append(_requirement_block(path, match["name"].strip(), text[match.end() : end]))
    return found


def _renames(text: str, path: str) -> list[StageRename]:
    """The renames of a `## RENAMED Requirements` section: each FROM line with the TO line after
    it. A line with no pair, and a section that holds no pair, raise `PlanReadError` (#5340)."""
    refused = PlanReadError(path, MESSAGES.roadmap.plan_read_bad_rename.format(path=path))
    found: list[StageRename] = []
    pending: str | None = None
    for line in text.splitlines():
        match = _RENAME_LINE.match(line)
        if match is None:
            continue
        # A FROM line needs no open FROM line before it, and a TO line needs one.
        if (match["side"] == "FROM") != (pending is None):
            raise refused
        if pending is None:
            pending = match["name"]
            continue
        try:
            found.append(StageRename(from_name=pending, to_name=match["name"]))
        except ValidationError as exc:
            raise refused from exc
        pending = None
    if pending is not None or (text and not found):
        raise refused
    return found


def _removals(text: str, path: str) -> list[StageRemoval]:
    """The removals of a `## REMOVED Requirements` section: each requirement header with the text
    after its `**Reason**:` mark and after its `**Migration**:` mark, each on one line. A header with
    no reason, and a section that holds no header, raise `PlanReadError` (#5340)."""
    refused = PlanReadError(path, MESSAGES.roadmap.plan_read_bad_removal.format(path=path))
    matches = list(_REQUIREMENT.finditer(text))
    if text and not matches:
        raise refused
    found: list[StageRemoval] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        _, marked, rest = text[match.end() : end].partition(_REASON_MARK)
        reason, _, migration = rest.partition(_MIGRATION_MARK)
        try:
            found.append(
                StageRemoval(
                    name=match["name"],
                    reason=_one_line(reason) if marked else "",
                    migration=_one_line(migration) or None,
                )
            )
        except ValidationError as exc:
            raise refused from exc
    return found


def _spec(path: str, text: str) -> StageSpec:
    match = _SPEC.match(path)
    if match is None:
        raise PlanReadError(path, MESSAGES.roadmap.plan_read_bad_spec.format(path=path))
    purpose = _section(text, "Purpose")
    return StageSpec(
        capability=match["capability"],
        purpose=_one_line(purpose) or None,
        added=_requirements(_section(text, "ADDED Requirements"), path),
        modified=_requirements(_section(text, "MODIFIED Requirements"), path),
        renamed=_renames(_section(text, "RENAMED Requirements"), path),
        removed=_removals(_section(text, "REMOVED Requirements"), path),
    )


def _builds_own(section: str) -> tuple[str, bool]:
    """The body of `## Existing Tool Considered` and whether it ends with the builds-own sentence
    (#5217). The writer writes the sentence as the last line of the section when the plan builds
    its own tool, and removes that marker line when reading `existing_tool` back."""
    lines = section.splitlines()
    if lines and lines[-1].strip() == _BUILDS_OWN:
        return _one_line("\n".join(lines[:-1])), True
    return _one_line(section), False


def _proposal(text: str) -> tuple[str, list[str], list[str], str, bool]:
    why = _section(text, "Why")
    if not why:
        raise PlanReadError(_PROPOSAL, MESSAGES.roadmap.plan_read_bad_proposal)
    what_changes = _bullets(_section(text, "What Changes"))
    # The writer adds this line at the end, and the model may also write it (#5205).
    if what_changes[-1:] == [MESSAGES.roadmap.stage_fits_one_pr]:
        what_changes.pop()
    feasibility = _bullets(_section(text, "Feasibility"))
    existing_tool, builds_own = _builds_own(_section(text, "Existing Tool Considered"))
    return _one_line(why), what_changes, feasibility, existing_tool, builds_own


def _weakened_check(line: str) -> WeakenedCheck:
    entry = _WEAKENED_ENTRY.fullmatch(line.removeprefix("- ").strip())
    reason = MESSAGES.roadmap.plan_read_bad_weakened.format(text=line.strip())
    if entry is None or not line.startswith("- "):
        raise PlanReadError(_PROPOSAL, reason)
    try:
        return WeakenedCheck(**entry.groupdict())
    except ValidationError as exc:
        raise PlanReadError(_PROPOSAL, reason) from exc


def weakened_checks(proposal_md: str) -> list[WeakenedCheck]:
    """The entries of `## Weakened checks` in the text of `proposal.md`. A line of the section in
    another form raises `PlanReadError`: a lost entry would stop a removal that a person allowed."""
    section = _section(proposal_md, _WEAKENED_TITLE)
    return [_weakened_check(line) for line in section.splitlines() if line.strip()]


def recorded_tests(checks: Sequence[WeakenedCheck]) -> frozenset[str]:
    """The tests that the `check` texts of `checks` name as `path::name`. A path alone or a name
    alone records no test: a path would also waive a test that a later commit adds to the file."""
    return frozenset(name for entry in checks for name in _RECORDED_TEST.findall(entry.check))


def _reference(line: str) -> StageReference:
    """The unchanged reference of a line of `## Unchanged references`. A line in another form
    raises `PlanReadError`: a lost reference would change the gate of a moved module."""
    match = _REFERENCE.match(line)
    reason = MESSAGES.roadmap.plan_read_bad_reference.format(text=line)
    if match is None:
        raise PlanReadError(_DESIGN, reason)
    try:
        return StageReference(
            path=match["path"], kind=match["kind"], unchanged=True, reason=match["reason"]
        )
    except ValidationError as exc:
        raise PlanReadError(_DESIGN, reason) from exc


def _references(text: str) -> list[StageReference]:
    """The references of `## Unchanged references` of `design.md`, which the writer writes for each
    reference that the plan keeps unchanged."""
    return [_reference(line) for line in _bullets(_section(text, _REFERENCES_TITLE))]


def _design(text: str) -> tuple[list[StageDecision], list[StageRejection], str]:
    decisions = [
        StageDecision(decision=name, reason=reason)
        for name, reason in _named_bullets(_section(text, "Decisions"))
    ]
    rejected = [
        StageRejection(alternative=name, evidence=reason)
        for name, reason in _named_bullets(_section(text, "Rejected alternatives"))
    ]
    security = _one_line(_section(text, "Security"))
    return decisions, rejected, security


def _spans(text: str) -> list[tuple[str, str]]:
    return [
        (match["text"], text[match.end() : match.end() + len(_NEW_MARK)])
        for match in _CODE_SPAN.finditer(text)
    ]


def created_paths(tasks_md: str) -> list[str]:
    """The paths that the groups of `tasks_md` mark `(new)`, each once, in file order. It reads the
    marks in the text of each group, so it names the files of a plan whose layout `read_change`
    refuses (#3492)."""
    found = (
        path
        for group in parse_task_groups(tasks_md)
        for path, mark in _spans(group.text)
        if mark.startswith(_NEW_MARK)
    )
    return list(dict.fromkeys(found))


def group_files(text: str) -> GroupFiles:
    """The paths of the `Reads: ... Changes: ...` line in the text of a group. Raises
    `PlanReadError` when the group has no such line."""
    match = _READS.search(text)
    if match is None:
        raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_tasks)
    reads = (
        []
        if match["reads"].strip() == MESSAGES.roadmap.stage_group_no_reads
        else [text for text, mark in _spans(match["reads"]) if not mark.startswith(_NEW_MARK)]
    )
    changes: list[str] = []
    creates: list[str] = []
    for path, mark in _spans(match["changes"]):
        changes.append(path)
        if mark.startswith(_NEW_MARK):
            creates.append(path)
    return GroupFiles(reads=reads, changes=changes, creates=creates)


def _task_texts(group: TaskGroup) -> list[str]:
    found: list[str] = []
    for task in group.tasks:
        match = _TASK_LINE.match(task.text)
        if match is None:
            raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_task.format(text=task.text))
        found.append(match["text"].strip())
    return found


def _verification_suffixes(text: str) -> list[str]:
    return [
        line.split("`", 2)[-1].strip()
        for line in text.splitlines()
        if line.strip().startswith("- Verification:")
    ]


def _split_process(text: str) -> tuple[str, str | None]:
    if _PROCESS_MARK and _PROCESS_MARK in text:
        work, _, process = text.partition(_PROCESS_MARK)
        return work.strip(), process.strip()
    return text.strip(), None


def _documents(text: str, changes: Sequence[str]) -> str:
    """The work of the documents task `text` of a group that changes `changes`: the text without
    the step that the writer adds at its end (`regenerates_documents`). A work that names the
    command of the step keeps it, so the reader cuts the step only at the end and only from a
    task that the writer gives one (#5952)."""
    if regenerates_documents(changes):
        return text.removesuffix(_DOCUMENTS_MARK).strip()
    return text.strip()


@dataclass(frozen=True)
class _Task:
    text: str
    verification: str | None
    suffix: str | None


def _task(group: TaskGroup, index: int) -> _Task:
    text = _task_texts(group)[index]
    suffixes = _verification_suffixes(group.text)
    task = group.tasks[index]
    if task.verification:
        return _Task(
            text=text,
            verification=task.verification[0],
            suffix=suffixes[index] if index < len(suffixes) else None,
        )
    match = _INLINE_VERIFY.search(text)
    if match is None:
        return _Task(text=text, verification=None, suffix=None)
    return _Task(
        text=text[: match.start()].strip(),
        verification=match["command"].strip(),
        suffix=match["suffix"].strip(),
    )


def _kind(group: TaskGroup, first: _Task, changes: Sequence[str]) -> GroupKind:
    """The kind of `group`: the word of its `Kind:` line when the word is a kind. A plan of the old
    form has no such line, or a word that is no kind (a hand edit such as `Kind: documentation.`),
    and the reader gives it the kind that its tasks and its changed paths give."""
    found = KIND_LINE.search(group.text)
    if found is not None and found["kind"] in _KINDS:
        return GroupKind(found["kind"])
    if first.suffix != FAILS_ON_BASE:
        return GroupKind.OTHER
    return GroupKind.BEHAVIOR if changes_source(changes) else GroupKind.MANIFEST


def _unmarked_verification(group: TaskGroup) -> str | None:
    """The reason of a code span on a `Verification:` line of `group` that does not start with
    `$ `, or None when every span marks its command (#4010).

    The reader takes a span without the marker as prose, so the group looks like an `other` group
    with no command. The marker error names the cause instead."""
    for line in group.text.splitlines():
        if not line.strip().startswith("- Verification:"):
            continue
        for span in re.findall(r"`([^`]*)`", line):
            if not span.startswith("$ "):
                return MESSAGES.roadmap.plan_read_unmarked_verification.format(
                    group=group.number, command=shown(span)
                )
    return None


def _verification_problems(group: TaskGroup, first: _Task) -> list[str]:
    """The reason for each verification command of `group` that the step cannot run. The step runs
    every code span of every `Verification:` line (`step_files`), so the reader judges all of
    them, and not the one command that the plan record keeps."""
    commands = dict.fromkeys(
        [*group.verification_commands, *([first.verification] if first.verification else [])]
    )
    return [
        MESSAGES.roadmap.plan_read_bad_verification.format(
            group=group.number, command=shown(command), reason=reason
        )
        for command in commands
        if (reason := verification_problem(command)) is not None
    ]


def _creates_lines(text: str, creates: Sequence[str]) -> dict[str, int]:
    """The line estimate of each created path of `creates`, from the `New lines:` line of the text
    of the group (#5217). A path with no entry gets the value 1, so a plan that the stage job wrote
    before that line still reads."""
    found = _NEW_LINES_LINE.search(text)
    estimates = (
        {match["path"]: int(match["lines"]) for match in _NEW_LINES_ENTRY.finditer(found["lines"])}
        if found is not None
        else {}
    )
    return {path: estimates.get(path, 1) for path in creates}


def _group(group: TaskGroup) -> StageGroup:
    files = group_files(group.text)
    creates_lines = _creates_lines(group.text, files.creates)
    if not group.tasks:
        raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_task.format(text=group.title))
    if problem := adds_problem(group.text):
        raise PlanReadError(_TASKS, problem)
    adds = list(group.added_names)
    first = _task(group, 0)
    if not first.text:
        raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_task.format(text=first.text))
    if unmarked := _unmarked_verification(group):
        raise PlanReadError(_TASKS, unmarked)
    if problems := _verification_problems(group, first):
        raise PlanReadError(_TASKS, " ".join(problems))
    kind = _kind(group, first, files.changes)
    if kind is not GroupKind.OTHER:
        # A `behavior` group and a `manifest` group have the same tasks: the case first, then
        # the work, then the documents task. The work is the whole second task, so a work that
        # names the command of the documents step reads back the same (#5952).
        if len(group.tasks) < 2:
            raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_task.format(text=first.text))
        implementation = _task(group, 1).text
        documentation = (
            _documents(_task(group, 2).text, files.changes) if len(group.tasks) > 2 else None
        )
        return StageGroup(
            title=group.title,
            kind=kind,
            reads=files.reads,
            changes=files.changes,
            creates=files.creates,
            creates_lines=creates_lines,
            adds=adds,
            test=first.text,
            implementation=implementation,
            documentation=documentation,
            verify=first.verification,
        )
    implementation, process = _split_process(first.text)
    other_documentation = (
        _documents(_task(group, 1).text, files.changes) if len(group.tasks) > 1 else None
    )
    return StageGroup(
        title=group.title,
        kind=GroupKind.OTHER,
        reads=files.reads,
        changes=files.changes,
        creates=files.creates,
        creates_lines=creates_lines,
        adds=adds,
        implementation=implementation,
        documentation=other_documentation,
        verify=first.verification,
        process=process,
    )


def _criterion(
    line: str, criterion: str, group: int | Literal["pending-person"], reason: str | None = None
) -> StageCriterion:
    """The `StageCriterion` of a line of the criteria section. A line that the model refuses, such
    as the group 0, raises `PlanReadError`."""
    try:
        return StageCriterion(criterion=criterion, group=group, reason=reason)
    except ValidationError as exc:
        reason = MESSAGES.roadmap.plan_read_bad_criterion_model.format(
            text=line, reason=_reasons(exc)
        )
        raise PlanReadError(_TASKS, reason) from exc


def _written_entry(text: str) -> tuple[str, str] | None:
    """The criterion and the reason that `text` holds as one JSON object with the keys `criterion`
    and `reason`, or None when `text` is no such object (#5956)."""
    try:
        entry = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(entry, dict):
        return None
    criterion, reason = entry.get("criterion"), entry.get("reason")
    if not isinstance(criterion, str) or not isinstance(reason, str):
        return None
    return criterion, reason


def _pending_criterion(line: str) -> StageCriterion:
    """The `pending-person` criterion of a line of the criteria section. The text after
    `Pending person: ` is one JSON object, and a line of an older plan holds the plain
    `{criterion}, {reason}` form, which has no single split (#5956)."""
    rest = line.removeprefix(_PENDING_PREFIX)
    written = _written_entry(rest)
    if written is not None:
        criterion, reason = written
    elif "., " in rest:
        criterion, _, reason = rest.partition("., ")
        criterion = f"{criterion}."
    else:
        criterion, _, reason = rest.partition(", ")
    if not criterion or not reason:
        raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_criterion.format(text=line))
    return _criterion(line, criterion.strip(), "pending-person", reason.strip())


def read_criteria(text: str) -> list[StageCriterion]:
    """The criteria of the `## Criteria` section of `tasks.md` (#3201). Each line of the section
    is one entry: a `Group <n>:` line, or a `Pending person: ` line that `_pending_criterion`
    reads. The implement step reads the criteria of a plan with this reader, so both steps split a
    line in one way (#5956)."""
    section = _section(text, _CRITERIA_TITLE)
    found: list[StageCriterion] = []
    for line in _bullets(section):
        if line.startswith(_PENDING_PREFIX):
            found.append(_pending_criterion(line))
            continue
        group, separator, criterion = line.partition(": ")
        if (
            not separator
            or not group.startswith("Group ")
            or not group.removeprefix("Group ").isdigit()
        ):
            raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_criterion.format(text=line))
        found.append(_criterion(line, criterion.strip(), int(group.removeprefix("Group "))))
    return found


def _reasons(exc: ValidationError) -> str:
    """The problems of a pydantic error as one line of text, with no trace and no link."""
    return " ".join(
        ".".join(str(part) for part in error["loc"]) + f": {error['msg']}"
        if error["loc"]
        else str(error["msg"])
        for error in exc.errors(include_url=False)
    )


def _read_group(group: TaskGroup) -> StageGroup:
    """The `StageGroup` of `group`. A group that the model refuses raises `PlanReadError`."""
    try:
        return _group(group)
    except ValidationError as exc:
        reason = MESSAGES.roadmap.plan_read_bad_group.format(
            title=group.title, reason=_reasons(exc)
        )
        raise PlanReadError(_TASKS, reason) from exc


def read_change(files: Mapping[str, str]) -> StageProposal:
    """The `StageProposal` that the change folder in `files` holds, by path from the repository
    root. A file that the reader cannot parse raises `PlanReadError` that names it, and no other
    error leaves the reader for a plan that is wrong in form."""
    root = _header(files)
    proposal_md = files[f"{root}/{_PROPOSAL}"]
    design_md = files[f"{root}/{_DESIGN}"]
    why, what_changes, feasibility, existing_tool, builds_own = _proposal(proposal_md)
    decisions, rejected, security = _design(design_md)
    groups = [_read_group(group) for group in parse_task_groups(files[f"{root}/{_TASKS}"])]
    specs = [
        _spec(path, text)
        for path, text in sorted(files.items())
        if _SPEC.match(path) and path.startswith(f"{root}/specs/")
    ]
    criteria = read_criteria(files[f"{root}/{_TASKS}"])
    try:
        return StageProposal(
            summary=_READ_SUMMARY,
            pull_request_body=why,
            why=why,
            what_changes=what_changes or [why],
            skip_specs=_skip_specs(files[f"{root}{_CHANGE_FILE}"]),
            feasibility=feasibility or [why],
            existing_tool=existing_tool or why,
            builds_own=builds_own,
            decisions=decisions,
            rejected=rejected,
            specs=specs,
            groups=groups,
            criteria=criteria,
            dependencies=_bullets(_section(proposal_md, "Dependencies")),
            references=_references(design_md),
            security=security,
            weakened_checks=weakened_checks(proposal_md),
        )
    except ValidationError as exc:
        raise PlanReadError(root, _reasons(exc)) from exc


def _group_facts(group: StageGroup) -> StageGroup:
    """`group` as the reader gives it back: its created paths in the order of its changed paths,
    each with the estimate that the files hold (#5217), and its documents task in the form that the
    writer renders."""
    creates = [path for path in group.changes if path in group.creates]
    documentation = group.documentation
    return group.model_copy(
        update={
            "creates": creates,
            "creates_lines": {path: group.creates_lines[path] for path in creates},
            "documentation": None if documentation is None else document_work(documentation),
        }
    )


def file_facts(proposal: StageProposal) -> StageProposal:
    """`proposal` as `read_change` gives it back from the files that `render_change` writes for it:
    the facts that the files hold, and each field of `FIELDS_NOT_IN_FILES` at the value of the
    reader. The files hold only the references whose `unchanged` is true, the specs in the order of
    their paths, the created paths of a group in the order of its changed paths, the line estimate
    and the builds-own mark of each group (#5217), and each documents task in the form of the
    writer. The contract holds for a text
    that holds no mark of the reader, such as an inline `verify that` phrase at the end of a
    process: the reader splits a text at such a mark."""
    return proposal.model_copy(
        update={
            "summary": _READ_SUMMARY,
            "pull_request_body": proposal.why,
            "weakened_checks": [],
            "groups": [_group_facts(group) for group in proposal.groups],
            "references": [ref for ref in proposal.references if ref.unchanged],
            "specs": sorted(proposal.specs, key=lambda spec: f"{spec.capability}/spec.md"),
        }
    )


# ── The files of a revision ───────────────────────────────────────────────────────────────


def tree_files(source: Path, rev: str, *, operation: str) -> list[str]:
    """The paths of the files that commit `rev` tracks."""
    listing = git(source, "ls-tree", "-r", "--name-only", "-z", rev, operation=operation)
    return [path for path in listing.split("\0") if path]


def files_at(source: Path, rev: str, paths: Sequence[str], *, operation: str) -> dict[str, str]:
    """The text of each of `paths` at commit `rev`."""
    return {path: git(source, "show", f"{rev}:{path}", operation=operation) for path in paths}


def change_root(files: Sequence[str], issue: int) -> tuple[str | None, list[str]]:
    """The change folder of `issue` among `files`, or the reasons that no one folder is found."""
    prefix = f"{CONST_OPENSPEC_CHANGES_DIR}/{issue}-"
    names = sorted(
        {
            path.split("/")[2]
            for path in files
            if path.startswith(prefix) and len(path.split("/")) > 3
        }
    )
    if len(names) == 1:
        return f"{CONST_OPENSPEC_CHANGES_DIR}/{names[0]}", []
    texts = MESSAGES.roadmap
    if not names:
        return None, [texts.plan_check_folder_none.format(issue=issue)]
    return None, [
        texts.plan_check_folder_many.format(
            count=len(names), issue=issue, folders=", ".join(f"`{name}`" for name in names)
        )
    ]


def merged_recorded_tests(source: Path, rev: str, issue: int, *, operation: str) -> frozenset[str]:
    """The tests that the plan of `issue` at commit `rev` records (`recorded_tests`). A commit with
    no active plan of `issue`, or with no `proposal.md` in that plan, records none. It reads only
    `proposal.md`, so a defect in another file of the plan does not change the guard. Raises
    `PlanReadError` for a section that the reader refuses."""
    files = tree_files(source, rev, operation=operation)
    root, _ = change_root(files, issue)
    path = f"{root}/{_PROPOSAL}"
    if root is None or path not in files:
        return frozenset()
    text = files_at(source, rev, [path], operation=operation)[path]
    return recorded_tests(weakened_checks(text))


def tasks_at(source: Path, rev: str, issue: int, *, operation: str) -> str:
    """The text of `tasks.md` of the active change of `issue` at commit `rev`. A commit with no
    active change of `issue`, such as one that holds the change archived, gives an empty text."""
    files = tree_files(source, rev, operation=operation)
    root, _ = change_root(files, issue)
    path = f"{root}/{_TASKS}"
    if root is None or path not in files:
        return ""
    return files_at(source, rev, [path], operation=operation)[path]


def scenario_names_at(
    source: Path, rev: str, *, operation: str, files: Sequence[str] | None = None
) -> dict[str, tuple[str, ...]]:
    """The name of each scenario of the base spec of each capability at commit `rev` (#3423).
    `files` is the paths of `rev` when the caller listed them already."""
    if not rev:
        return {}
    scenarios: dict[str, tuple[str, ...]] = {}
    for path in tree_files(source, rev, operation=operation) if files is None else files:
        match = _SPEC_FILE.match(path)
        if match is not None:
            text = files_at(source, rev, [path], operation=operation)[path]
            scenarios[match["capability"]] = read_spec(text).scenarios
    return scenarios


def specs_at(
    source: Path, rev: str, *, operation: str, files: Sequence[str] | None = None
) -> tuple[frozenset[str], dict[str, tuple[str, ...]]]:
    """The capabilities of the base specs at commit `rev`, and the requirement names of each.
    `files` is the paths of `rev` when the caller listed them already (#3430)."""
    if not rev:
        return frozenset(), {}
    specs: dict[str, BaseSpec] = {}
    for path in tree_files(source, rev, operation=operation) if files is None else files:
        match = _SPEC_FILE.match(path)
        if match is not None:
            text = files_at(source, rev, [path], operation=operation)[path]
            specs[match["capability"]] = read_spec(text)
    return frozenset(specs), {name: spec.requirements for name, spec in specs.items()}


_GROUP_FIELDS: Final[tuple[str, ...]] = (
    "title",
    "kind",
    "reads",
    "changes",
    "creates",
    "adds",
    "test",
    "implementation",
    "verify",
    "process",
    "documentation",
)


@dataclass(frozen=True)
class ReadBackDifference:
    """One fact of a plan that reads back with another value (#5952). `problem` names the fact as
    `read_back_problems` does. `place` is where the first difference is in the fact: the index
    of an entry, the name of a field, and the index of a character in a text, as `[1].reason`.
    `written` is the value of `file_facts` there and `read` the value that the reader gives, each
    as Python shows it (`repr`), masked (`mask_secrets`) and cut to
    `CONST_ROADMAP_READ_BACK_VALUE_MAX_CHARS`. A text value starts
    `CONST_ROADMAP_READ_BACK_TEXT_BEFORE_CHARS` before its first different character."""

    problem: str
    place: str
    written: str
    read: str


class _NoEntry:
    """The value at an index past the end of the shorter list."""

    def __repr__(self) -> str:
        return "<no entry>"


_NO_ENTRY: Final[_NoEntry] = _NoEntry()


def _first_index(written: Sequence[object], read: Sequence[object]) -> int:
    """The index of the first entry or character that differs, or the length of the shorter."""
    return next(
        (
            index
            for index, pair in enumerate(zip(written, read, strict=False))
            if pair[0] != pair[1]
        ),
        min(len(written), len(read)),
    )


def _first_difference(written: object, read: object, place: str = "") -> tuple[str, str, str]:
    """The place of the first difference between `written` and `read`, and the two values there,
    masked and cut. A model goes on to its first field that differs, and a list to its first
    entry that differs. A text gives the index of its first different character, counted in the
    masked text, so that no cut leaves a part of a secret that the mask does not know."""
    if isinstance(written, BaseModel) and type(written) is type(read):
        name = next(
            (
                key
                for key in type(written).model_fields
                if getattr(written, key) != getattr(read, key)
            ),
            None,
        )
        if name is not None:
            return _first_difference(getattr(written, name), getattr(read, name), f"{place}.{name}")
    if isinstance(written, str) and isinstance(read, str):
        written, read = mask_secrets(written), mask_secrets(read)
        index = _first_index(written, read)
        start = max(0, index - CONST_ROADMAP_READ_BACK_TEXT_BEFORE_CHARS)
        return f"{place}[{index}]", _shown(written[start:]), _shown(read[start:])
    if isinstance(written, list | tuple) and isinstance(read, list | tuple):
        index = _first_index(written, read)
        if index < len(written) and index < len(read):
            return _first_difference(written[index], read[index], f"{place}[{index}]")
        return (
            f"{place}[{index}]",
            _shown(written[index] if index < len(written) else _NO_ENTRY),
            _shown(read[index] if index < len(read) else _NO_ENTRY),
        )
    return place, _shown(written), _shown(read)


def _shown(value: object) -> str:
    """`value` as Python shows it, masked and cut, for one log line."""
    return mask_secrets(repr(value))[:CONST_ROADMAP_READ_BACK_VALUE_MAX_CHARS]


def _difference(problem: str, written: object, read: object) -> ReadBackDifference:
    place, written_value, read_value = _first_difference(written, read)
    return ReadBackDifference(problem=problem, place=place, written=written_value, read=read_value)


def read_back_differences(
    files: Mapping[str, str], proposal: StageProposal
) -> list[ReadBackDifference]:
    """Each fact that `read_change` reads back from `files` with a value other than
    `file_facts(proposal)`, with the place and the two values of its first difference (#5952).

    The check compares each group (title, kind, reads, changes, creates, adds, test, implementation,
    verify, process, documentation), the unchanged references and the criteria. It does not
    compare specs, because `_restored` puts back base scenarios that the proposal does not hold."""
    read = read_change(files)
    expected = file_facts(proposal)
    differences: list[ReadBackDifference] = []

    if len(read.groups) != len(expected.groups):
        problem = f"group count: read {len(read.groups)} != expected {len(expected.groups)}"
        differences.append(_difference(problem, expected.groups, read.groups))
    for i, (read_group, exp_group) in enumerate(zip(read.groups, expected.groups, strict=False), 1):
        differences.extend(
            _difference(
                f"group {i}: {field}", getattr(exp_group, field), getattr(read_group, field)
            )
            for field in _GROUP_FIELDS
            if getattr(read_group, field) != getattr(exp_group, field)
        )

    for field in ("references", "criteria"):
        if getattr(read, field) != getattr(expected, field):
            differences.append(_difference(field, getattr(expected, field), getattr(read, field)))

    return differences


def read_back_problems(files: Mapping[str, str], proposal: StageProposal) -> list[str]:
    """The problem of each fact that `read_back_differences` finds: the group and the field that
    differ, with no text of the plan (#5214)."""
    return [difference.problem for difference in read_back_differences(files, proposal)]
