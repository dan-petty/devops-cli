"""The `openspec` reader of the project review catalog (#4692): the deltas of the changes that the
window archived, and the requirement totals at the base and at the head.

git names the files that the window added under `openspec/changes/archive/`, and one `git grep`
of every line gives their text at the head (`<head>:<path>\0<line number>\0<line>`). The reader
writes each archived change that holds `specs/` into a temporary root as an active change, and
`openspec show <change> --json --deltas-only` reads its deltas there, through `isolated_openspec`,
in a few workers. `git grep -c` counts the `### Requirement:` headings under `openspec/specs` at
the base and at the head. The reader changes no file of the checkout.

The git reads give text, so a test answers them from a recorded transcript. A text read turns CRLF
and a lone carriage return into one line end and a byte that is not UTF-8 into U+FFFD, so the
reader counts no bytes: each line carries its own path, and a line with no path continues the line
before it. An empty file gives no line, and its text is empty.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Final

from devops_cli.config.commands import BIN_NODE, BIN_OPENSPEC
from devops_cli.config.defaults import DEFAULT_ROADMAP_REVIEW_OPENSPEC_WORKERS
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.git.operations import git_argv
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import OpenSpecTool, output_of
from devops_cli.roadmap.project_review.catalog import ReaderKind
from devops_cli.roadmap.project_review.git_read import query_text, run_git
from devops_cli.roadmap.project_review.readers import Reads
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor as ThreadPoolExecutor

ARCHIVE: Final = "openspec/changes/archive"
SPECS: Final = "openspec/specs"
REQUIREMENT: Final = "^### Requirement:"
_GIT_TIMEOUT_SECONDS: Final = 300.0
# The exit code of `git grep` that finds no line.
_NO_MATCH: Final = 1
# Relative path of `@fission-ai/openspec`'s JSON converter beside `bin/openspec.js` (#10006).
_CONVERTER_RELATIVE_PATH: Final = Path("dist") / "core" / "converters" / "json-converter.js"
_BATCH_READER_SCRIPT: Final = """
import path from 'path';
import { existsSync, readFileSync } from 'fs';
import { pathToFileURL } from 'url';
const [converterPath, rootDir] = process.argv.slice(1);
const { JsonConverter } = await import(pathToFileURL(converterPath).href);
const converter = new JsonConverter();
const names = JSON.parse(readFileSync(0, 'utf-8'));
const shown = [];
const unread = [];
for (const name of names) {
  const proposalPath = path.join(rootDir, 'openspec', 'changes', name, 'proposal.md');
  if (!existsSync(proposalPath)) {
    unread.push({ id: name, reason: `Change "${name}" has no proposal.md yet.` });
    continue;
  }
  try {
    const raw = await converter.convertChangeToJson(proposalPath);
    const parsed = JSON.parse(raw);
    shown.push({
      id: name,
      deltas: (parsed.deltas || []).map((delta) => ({
        spec: delta.spec ?? null,
        operation: delta.operation ?? null,
        requirement: delta.requirement ? (delta.requirement.name ?? null) : null,
      })),
    });
  } catch (error) {
    unread.push({ id: name, reason: error?.message || String(error) });
  }
}
process.stdout.write(JSON.stringify({ shown, unread }));
""".strip()


def archived_args(base: str, head: str) -> tuple[str, ...]:
    """The files that the window from `base` to `head` added under the archive of changes."""
    return ("diff", "--name-only", "-z", "--diff-filter=A", base, head, "--", f"{ARCHIVE}/")


def lines_args(head: str, folders: Sequence[str]) -> tuple[str, ...]:
    """Each line of each text file under `folders` at `head`, with its path and its number. The
    options override a `grep` setting of the person that would change the form."""
    return (
        "grep",
        "-z",
        "-n",
        "-I",
        "-F",
        "--no-column",
        "--no-color",
        "-e",
        "",
        head,
        "--",
        *folders,
    )


def requirement_args(rev: str) -> tuple[str, ...]:
    """The `### Requirement:` headings of each spec at `rev`, counted for each file."""
    return ("grep", "-c", "-E", "-e", REQUIREMENT, rev, "--", SPECS)


def show_args(change: str) -> tuple[str, ...]:
    """The deltas of the active change `change`, as JSON."""
    return ("show", change, "--json", "--deltas-only", "--no-interactive")


@dataclass(frozen=True)
class ArchivedChange:
    """A change that the window archived: its folder name and the text of each of its files, by
    the path under the folder."""

    name: str
    files: Mapping[str, str]


def _texts(answer: str, head: str) -> dict[str, str]:
    """The text of each file of a `git grep -z -n` answer at `head`, by path."""
    lines: dict[str, list[str]] = defaultdict(list)
    held: list[str] | None = None
    prefix = f"{head}:"
    for line in answer.split("\n")[:-1]:
        name, found, rest = line.partition("\0")
        if found and name.startswith(prefix):
            held = lines[name.removeprefix(prefix)]
            held.append(rest.partition("\0")[2])
        elif held:
            held[-1] += "\n" + line
    return {path: "\n".join(text) + "\n" for path, text in lines.items()}


def _lines(checkout: Path, head: str, folders: Sequence[str]) -> str:
    """The answer of `lines_args`; empty when the folders hold no line."""
    args = lines_args(head, folders)
    done = run_subprocess(
        git_argv(checkout, *args), quiet=True, local_read=True, timeout=_GIT_TIMEOUT_SECONDS
    )
    if done.returncode == _NO_MATCH and not (done.stdout or "").strip():
        return ""
    if done.returncode != 0:
        error = (done.stderr or "").strip().splitlines()
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_git_failed.format(
                command=query_text(lines_args(head, [f"{ARCHIVE}/..."])),
                error=error[0] if error else done.returncode,
            )
        )
    return done.stdout or ""


def archived_changes(checkout: Path, base: str, head: str) -> list[ArchivedChange]:
    """Each change that the window archived and that holds `specs/`, by folder name, with the
    text of its files at `head`."""
    names = [name for name in run_git(checkout, archived_args(base, head)).split("\0") if name]
    by_change: dict[str, list[str]] = defaultdict(list)
    for name in names:
        parts = PurePosixPath(name).relative_to(ARCHIVE).parts
        if len(parts) >= 2:
            by_change[parts[0]].append("/".join(parts[1:]))
    kept = {
        change: sorted(files)
        for change, files in sorted(by_change.items())
        if any(path.startswith("specs/") for path in files)
    }
    if not kept:
        return []
    texts = _texts(_lines(checkout, head, [f"{ARCHIVE}/{change}/" for change in kept]), head)
    return [
        ArchivedChange(
            change, {path: texts.get(f"{ARCHIVE}/{change}/{path}", "") for path in files}
        )
        for change, files in kept.items()
    ]


def requirement_total(checkout: Path, rev: str) -> int:
    """The `### Requirement:` headings under `openspec/specs` at `rev`; 0 when none."""
    args = requirement_args(rev)
    done = run_subprocess(
        git_argv(checkout, *args), quiet=True, local_read=True, timeout=_GIT_TIMEOUT_SECONDS
    )
    if done.returncode == _NO_MATCH and not (done.stdout or "").strip():
        return 0
    if done.returncode != 0:
        error = (done.stderr or "").strip().splitlines()
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_git_failed.format(
                command=query_text(args), error=error[0] if error else done.returncode
            )
        )
    return sum(int(line.rpartition(":")[2]) for line in (done.stdout or "").splitlines() if line)


def _deltas(answer: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "spec": delta.get("spec"),
            "operation": delta.get("operation"),
            "requirement": (delta.get("requirement") or {}).get("name"),
        }
        for delta in answer.get("deltas", [])
    ]


def _refusal(run: Any) -> str:
    """Why `openspec show` refused a change: the messages of its JSON status, else the first
    line of its output."""
    try:
        status = json.loads(run.stdout or "").get("status", [])
        messages = [str(entry["message"]) for entry in status if "message" in entry]
    except ValueError, AttributeError, TypeError, KeyError:
        messages = []
    if messages:
        return "; ".join(messages)
    lines = (output_of(run) or "").strip().splitlines()
    return lines[0] if lines else f"exit code {run.returncode}"


def _show(tool: OpenSpecTool, change: str, root: Path) -> dict[str, Any] | str:
    """The JSON of `openspec show` for `change`, or the reason when the tool refuses it. A
    change that the tool cannot parse, such as a proposal with no Why section, is data of the
    review, so the other changes are still read."""
    run = tool.run(show_args(change), root)
    if run.returncode != 0:
        return _refusal(run)
    try:
        answer: dict[str, Any] = json.loads(run.stdout)
    except ValueError as error:
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_openspec_not_json.format(change=change, text=run.stdout[:128])
        ) from error
    return answer


def _converter_module(tool: OpenSpecTool) -> Path | None:
    """Return the `@fission-ai/openspec` `JsonConverter` module beside the PATH `openspec` binary,
    or None when `node` or that module is absent (#10006)."""
    if tool.program != BIN_OPENSPEC or not shutil.which(BIN_NODE):
        return None
    resolved = shutil.which(BIN_OPENSPEC)
    if not resolved:
        return None
    pkg_root = Path(os.path.realpath(resolved)).parent.parent
    converter = pkg_root / _CONVERTER_RELATIVE_PATH
    return converter if converter.is_file() else None


def _shown_batch(
    tool: OpenSpecTool,
    changes: Sequence[ArchivedChange],
    root: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]] | None:
    """Read all archived changes in one `node` process via `@fission-ai/openspec`'s `JsonConverter`,
    or return None to fall back to per-change `openspec show` (#10006)."""
    converter = _converter_module(tool)
    if converter is None:
        return None
    done = run_subprocess(
        [BIN_NODE, "--input-type=module", "-e", _BATCH_READER_SCRIPT, str(converter), str(root)],
        input=json.dumps([change.name for change in changes]),
        cwd=root,
        env=tool.environment,
        quiet=True,
        timeout=_GIT_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        return None
    try:
        parsed = json.loads(done.stdout or "")
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    shown = parsed.get("shown")
    unread = parsed.get("unread")
    if not isinstance(shown, list) or not isinstance(unread, list):
        return None
    return shown, unread


def _shown(
    changes: Sequence[ArchivedChange],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """The deltas of each change, read in a temporary root by `@fission-ai/openspec`'s converter in
    one `node` process (falling back to `openspec show`), and each change refused with its
    reason."""
    from devops_cli.openspec.tool import isolated_openspec

    with tempfile.TemporaryDirectory(prefix="project-review-openspec-") as scratch:
        root = Path(scratch)
        for change in changes:
            for path, text in change.files.items():
                target = root / "openspec" / "changes" / change.name / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
        # The pinned `openspec` on PATH, never one that the reviewed clone commits: a program of
        # the clone could read the credentials of the review from its parent (#9966).
        with isolated_openspec() as tool:
            batch = _shown_batch(tool, changes, root)
            if batch is not None:
                return batch
            with ThreadPoolExecutor(DEFAULT_ROADMAP_REVIEW_OPENSPEC_WORKERS) as pool:
                answers = list(pool.map(lambda change: _show(tool, change.name, root), changes))
    shown = [
        {"id": change.name, "deltas": _deltas(answer)}
        for change, answer in zip(changes, answers, strict=True)
        if not isinstance(answer, str)
    ]
    unread = [
        {"id": change.name, "reason": answer}
        for change, answer in zip(changes, answers, strict=True)
        if isinstance(answer, str)
    ]
    return shown, unread


def read_openspec(checkout: Path, base: str, head: str, reads: Reads) -> dict[str, Any]:
    """The deltas of each change that the window archived, each change that `openspec show`
    refused with its reason, and the requirement totals at the base and at the head, as
    `{"changes": [{"id", "deltas"}], "unread": [{"id", "reason"}], "requirements": {"base",
    "head"}}`."""
    changes = archived_changes(checkout, base, head)
    reads.add(ReaderKind.OPENSPEC, len(changes))
    shown, unread = _shown(changes) if changes else ([], [])
    return {
        "changes": shown,
        "unread": unread,
        "requirements": {
            "base": requirement_total(checkout, base),
            "head": requirement_total(checkout, head),
        },
    }
