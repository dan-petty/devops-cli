"""The project brain in a stage run and in an implement run (#9695, decision 6 of #9643).

The agent container holds no credential of the store (ADR 0061), so files of the run folder are the
only way between the agent and the brain:

- `prepare` reads the job digest of the repository, ranks it for the item and writes
  `work/brain-digest.md` (`prepare_brain`). A holdout run gets no digest.
- The task names that file as data, and asks for at most one lesson and for a flag on each entry
  that is wrong (`brain_task`). The agent writes them to `.brain/proposals.jsonl` in its clone,
  which git ignores there.
- The agent phase moves a valid file to `out/` and deletes `.brain/` (`hand_over_brain`).
- `publish` checks the file again, because the agent can write the run folder, and sends the
  proposals with origin `job` (`publish_brain`).

The brain helps a run and never decides it: a store that fails, hangs or holds nothing leaves the
run as it is.
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import shutil
import threading
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from devops_cli.ai.context_budget import count_tokens
from devops_cli.ai.lexical import bm25_scores
from devops_cli.config.constants import (
    CONST_GIT_INFO_EXCLUDE_RELATIVE,
    CONST_ROADMAP_BRAIN_CLONE_DIR,
    CONST_ROADMAP_BRAIN_CLONE_FILE,
    CONST_ROADMAP_BRAIN_DIGEST_FILE,
    CONST_ROADMAP_BRAIN_OUT_FILE,
    CONST_ROADMAP_BRAIN_PROPOSALS_MAX_BYTES,
)
from devops_cli.config.settings import RoadmapBrainConfig, load_settings
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.brain_durable import kind_rank
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_jobdigest import read_job_digest
from devops_cli.roadmap.brain_store import Caller, ProposalRequest, propose, store_client
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.hash_share import in_hash_share
from devops_cli.roadmap.job_result import BrainArm, JobBrain
from devops_cli.roadmap.phases.files import RunFolders, read_output, read_run_file
from devops_cli.telemetry.instruments import (
    BRAIN_JOB_EXPOSED_TOTAL,
    BRAIN_JOB_WRONG_FLAGS_TOTAL,
    BRAIN_PROPOSALS_TOTAL,
    emit,
)

logger = logging.getLogger("devops_cli.roadmap.brain")

_HOLDOUT_SALT: Final[str] = "brain-holdout"
_CLONE_FILE: Final[str] = f"{CONST_ROADMAP_BRAIN_CLONE_DIR}/{CONST_ROADMAP_BRAIN_CLONE_FILE}"
_ENTRY: Final[str] = "entry:"
# What the digest shows of an entry, beside its id.
_SHOWN: Final[tuple[str, ...]] = ("kind", "scope", "title", "body", "updated_at")
# `propose` asks each record of a job for a topic. The entry of a flag is its topic, so all flags
# share one key.
_FLAG_TOPIC: Final[str] = "check:wrong"
_UNSENT: Final[str] = "unsent"
# What a store that fails can raise. No other error is a fault of the store.
_STORE_ERRORS: Final = (DevOpsCLIError, ValkeyError, OSError)
_CHECK_OR_TEST: Final = re.compile(r"(?:check|test):\S[^\n]*")
_TOOL: Final = re.compile(r"tool:pkg:[a-z][a-z0-9.+-]*/\S+")
_PATH: Final[str] = "path:"
_ITEMS: Final = re.compile(r"items:([1-9][0-9]*(?:,[1-9][0-9]*)*)")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RunBrain(_Model):
    """What `prepare` gave one run of the brain. The state file holds it for `publish`, and the
    inputs hold it for the agent phase: the name of the run, its arm, the ids of the entries in the
    digest, and the path of the digest file, empty when no entry is in it."""

    run: str
    arm: BrainArm
    exposed: tuple[str, ...] = ()
    digest: str = ""


class _Lesson(_Model):
    topic: str
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)


class _Flag(_Model):
    wrong: str


_LINE: Final[TypeAdapter[_Lesson | _Flag]] = TypeAdapter(_Lesson | _Flag)


@dataclass(frozen=True)
class _Proposals:
    """The lessons of a proposals file, and the ids of the entries that it flags as wrong."""

    lessons: tuple[_Lesson, ...] = ()
    flags: tuple[str, ...] = ()


# ── prepare ──


def prepare_brain(
    folders: RunFolders, clone: Path, *, repo: str, title: str, body: str, run: str
) -> RunBrain:
    """The digest of the run `run` for the item `title` and `body`, in `work/` of `folders`, and
    the exclude line of `.brain/` in `clone`. A run in the holdout gets no file. A run with no name
    is one that a person started: it is no part of the measure, so it always gets a digest."""
    _exclude(clone)
    config = load_settings().roadmap.brain
    if run and in_hash_share(f"{_HOLDOUT_SALT}:{run}", config.job_holdout_percent / 100):
        return RunBrain(run=run, arm=BrainArm.HOLDOUT)
    ranked = _ranked(_read(repo, config.job_prepare_seconds), f"{title}\n{body}")
    texts = MESSAGES.roadmap
    try:
        text, exposed = _digest_text(ranked, config.job_digest_max_tokens)
    except DevOpsCLIError as exc:
        logger.warning(texts.brain_digest_unread.format(reason=type(exc).__name__))
        text, exposed = "", ()
    file = folders.work / CONST_ROADMAP_BRAIN_DIGEST_FILE
    file.write_text(text or f"{texts.brain_digest_empty}\n", encoding="utf-8")
    return RunBrain(
        run=run or f"manual-{uuid.uuid4().hex[:8]}",
        arm=BrainArm.DIGEST,
        exposed=exposed,
        digest=str(file) if exposed else "",
    )


def _exclude(clone: Path) -> None:
    """Name `.brain/` in the exclude file of `clone`, so `git add -A` of the agent leaves it out."""
    path = clone / CONST_GIT_INFO_EXCLUDE_RELATIVE
    path.parent.mkdir(parents=True, exist_ok=True)
    held = path.read_text(encoding="utf-8") if path.is_file() else ""
    line = f"{CONST_ROADMAP_BRAIN_CLONE_DIR}/"
    if line not in held.splitlines():
        end = "" if not held or held.endswith("\n") else "\n"
        path.write_text(f"{held}{end}{line}\n", encoding="utf-8")


def _read(repo: str, seconds: float) -> list[dict[str, Any]]:
    """The entries of the job digest of `repo`; none for a store that fails or that gives no answer
    in `seconds`."""
    entries: list[dict[str, Any]] = []
    reasons: list[str] = []

    def read() -> None:
        try:
            entries.extend(read_job_digest(store_client(), RepoRef(repo)))
        except _STORE_ERRORS as exc:
            reasons.append(str(exc))

    if not _bounded(read, seconds):
        reasons.append(f"no answer in {seconds:g} s")
    if reasons:
        logger.warning(MESSAGES.roadmap.brain_digest_unread.format(reason=reasons[0]))
        return []
    return entries


def _bounded(work: Callable[[], None], seconds: float) -> bool:
    """Run `work` for at most `seconds`, and give whether it ended. It runs in a daemon thread with
    the context of the caller, so a store that hangs holds neither the phase nor the exit of the
    process."""
    worker = threading.Thread(
        target=contextvars.copy_context().run, args=(work,), name="job-brain", daemon=True
    )
    worker.start()
    worker.join(seconds)
    return not worker.is_alive()


def _ranked(entries: Sequence[Mapping[str, Any]], query: str) -> list[Mapping[str, Any]]:
    """`entries` by the rank of their kind, then by the BM25 score of their text for `query`. Equal
    entries keep the order of the digest, the newest first."""
    texts = [f"{entry['title']}\n{entry['body']}" for entry in entries]
    scores = {match.index: match.score for match in bm25_scores(query, texts)}
    order = sorted(
        range(len(entries)), key=lambda at: (kind_rank(entries[at]), -scores.get(at, 0.0))
    )
    return [entries[at] for at in order]


def _digest_text(entries: Sequence[Mapping[str, Any]], limit: int) -> tuple[str, tuple[str, ...]]:
    """The digest of `entries` of at most `limit` tokens, and the ids in it. It holds whole entries
    only: one that does not fit gives its place to the next one that does. No entry gives no
    text."""
    text = f"{MESSAGES.roadmap.brain_digest_head}\n"
    ids: list[str] = []
    for entry in entries:
        longer = f"{text}\n{_block(entry)}\n"
        if count_tokens(longer) <= limit:
            text = longer
            ids.append(str(entry["identifier"]))
    return (text if ids else ""), tuple(ids)


def _block(entry: Mapping[str, Any]) -> str:
    """One entry as JSON on one line in a fenced block. JSON writes each line end of a body as
    `\\n`, so no text of an entry starts a line, and no text ends the block."""
    data = json.dumps({name: entry[name] for name in _SHOWN})
    fence = code_fence(data)
    return f"## {_ENTRY}{entry['identifier']}\n\n{fence}json\n{data}\n{fence}"


# ── agent ──


def brain_task(brain: RunBrain | None) -> tuple[str, ...]:
    """The parts of the task of the agent about the brain: the digest, when it holds an entry, and
    the file for its own lesson and flags."""
    if brain is None:
        return ()
    texts = MESSAGES.roadmap
    lesson = texts.agent_task_brain_lesson.format(file=_CLONE_FILE)
    if not brain.digest:
        return (lesson,)
    flags = load_settings().roadmap.brain.job_wrong_per_run
    return (
        texts.agent_task_brain_digest.format(file=brain.digest),
        lesson,
        texts.agent_task_brain_wrong.format(digest=brain.digest, file=_CLONE_FILE, flags=flags),
    )


def hand_over_brain(folders: RunFolders, clone: Path, brain: RunBrain | None) -> int:
    """Move the proposals file of the agent from `clone` to `out/` and delete `.brain/`. The result
    is the count of files that are refused: a refused file is dropped, and the run goes on."""
    folder = clone / CONST_ROADMAP_BRAIN_CLONE_DIR
    try:
        if brain is None or not os.path.lexists(folder / CONST_ROADMAP_BRAIN_CLONE_FILE):
            return 0
        data = read_run_file(
            folders,
            folder,
            CONST_ROADMAP_BRAIN_CLONE_FILE,
            limit=CONST_ROADMAP_BRAIN_PROPOSALS_MAX_BYTES,
        )
        _proposals(data, brain.exposed, load_settings().roadmap.brain)
        (folders.out / CONST_ROADMAP_BRAIN_OUT_FILE).write_bytes(data)
    except PhaseOutputError as exc:
        logger.warning(MESSAGES.roadmap.brain_proposals_dropped.format(reason=exc))
        return 1
    finally:
        _delete(folder)
    return 0


def _delete(folder: Path) -> None:
    """Delete `.brain/`, which the agent can also make a file or a link. A path that the agent keeps
    from it ends no run: `publish` refuses each commit that holds one."""
    try:
        if folder.is_symlink() or folder.is_file():
            folder.unlink()
        else:
            shutil.rmtree(folder, ignore_errors=True)
    except OSError as exc:
        logger.warning(MESSAGES.roadmap.brain_folder_kept.format(reason=exc))


def _proposals(data: bytes, exposed: Collection[str], config: RoadmapBrainConfig) -> _Proposals:
    """The proposals of the file `data`, or `PhaseOutputError` for a file that is refused. A reason
    holds no text of the file."""
    try:
        lines = [line for line in data.decode("utf-8").split("\n") if line.strip()]
        found = [_LINE.validate_json(line) for line in lines]
    except (UnicodeDecodeError, ValidationError) as exc:
        raise PhaseOutputError("a line is not one lesson or one flag") from exc
    lessons = tuple(line for line in found if isinstance(line, _Lesson))
    named = [line.wrong for line in found if isinstance(line, _Flag)]
    if len(lessons) > config.job_per_run:
        raise PhaseOutputError(f"more than {config.job_per_run} lesson")
    if len(named) > config.job_wrong_per_run:
        raise PhaseOutputError(f"more than {config.job_wrong_per_run} flags")
    if not all(_is_topic(lesson.topic) for lesson in lessons):
        raise PhaseOutputError("a lesson has no topic key of the closed set")
    known = {f"{_ENTRY}{name}" for name in exposed}
    if not known.issuperset(named):
        raise PhaseOutputError("a flag names no entry of the digest of this run")
    return _Proposals(lessons, tuple(dict.fromkeys(name.removeprefix(_ENTRY) for name in named)))


def _is_topic(topic: str) -> bool:
    """Whether `topic` is a key of the closed set in its one form, so two runs with the same lesson
    give the same key: the numbers of `items:` are sorted and each once, and a `path:` is relative
    to the root of the repository."""
    if (items := _ITEMS.fullmatch(topic)) is not None:
        numbers = [int(number) for number in items[1].split(",")]
        return numbers == sorted(set(numbers))
    if topic.startswith(_PATH):
        path = topic.removeprefix(_PATH)
        return (
            path == PurePosixPath(path).as_posix()
            and path == path.strip()
            and path != "."
            and "\n" not in path
            and not path.startswith("/")
            and ".." not in PurePosixPath(path).parts
        )
    return bool(_CHECK_OR_TEST.fullmatch(topic) or _TOOL.fullmatch(topic))


# ── publish ──


def publish_brain(
    folders: RunFolders,
    brain: RunBrain | None,
    *,
    repo: str,
    row: str,
    engine: str,
    dropped: int = 0,
) -> JobBrain | None:
    """Send the proposals of the agent, and give what the result line holds of the brain; None for
    a run that `prepare` ended. `row` is the row of the run (`stage` or `implement`), `engine` its
    agent engine and `dropped` the count that the agent phase gave. It raises no error."""
    if brain is None:
        return None
    config = load_settings().roadmap.brain
    found = _Proposals()
    if os.path.lexists(folders.out / CONST_ROADMAP_BRAIN_OUT_FILE):
        try:
            data = read_output(
                folders,
                CONST_ROADMAP_BRAIN_OUT_FILE,
                limit=CONST_ROADMAP_BRAIN_PROPOSALS_MAX_BYTES,
            )
            found = _proposals(data, brain.exposed, config)
        except PhaseOutputError as exc:
            logger.warning(MESSAGES.roadmap.brain_proposals_dropped.format(reason=exc))
            dropped += 1
    caller = Caller(GateOrigin.JOB, engine, scope=repo, run=brain.run)
    unsent = _send(caller, _requests(found, repo), config.job_publish_seconds)
    if unsent:
        emit(BRAIN_PROPOSALS_TOTAL, unsent, {"outcome": _UNSENT})
        logger.warning(MESSAGES.roadmap.brain_proposals_unsent.format(count=unsent))
    if brain.exposed:
        emit(BRAIN_JOB_EXPOSED_TOTAL, len(brain.exposed), {"row": row})
    if found.flags:
        emit(BRAIN_JOB_WRONG_FLAGS_TOTAL, len(found.flags), {"row": row})
    return JobBrain(
        arm=brain.arm,
        exposed=brain.exposed,
        wrong_flags=len(found.flags),
        unsent=unsent,
        dropped=dropped,
    )


def _requests(found: _Proposals, repo: str) -> list[ProposalRequest]:
    lessons = [
        ProposalRequest(
            op="add",
            kind="lesson",
            scope=repo,
            title=lesson.title,
            body=lesson.body,
            topic=lesson.topic,
        )
        for lesson in found.lessons
    ]
    flags = [
        ProposalRequest(op="wrong", kind="", scope=repo, identifier=name, topic=_FLAG_TOPIC)
        for name in found.flags
    ]
    return [*lessons, *flags]


def _send(caller: Caller, requests: Sequence[ProposalRequest], seconds: float) -> int:
    """Send `requests` in at most `seconds`, and give the count of those that the store did not
    answer. A refusal of the gate or of a cap is an answer: `propose` logs it with its rule. No
    request goes out after the time."""
    if not requests:
        return 0
    answered: list[str] = []
    stop = threading.Event()

    def send() -> None:
        for request in requests:
            if stop.is_set():
                return
            try:
                answered.append(propose(caller, request).answer)
            except _STORE_ERRORS as exc:
                error = type(exc).__name__
                logger.warning(MESSAGES.roadmap.brain_proposal_failed.format(error=error))

    _bounded(send, seconds)
    stop.set()
    return len(requests) - len(answered)


__all__ = ["RunBrain", "brain_task", "hand_over_brain", "prepare_brain", "publish_brain"]
