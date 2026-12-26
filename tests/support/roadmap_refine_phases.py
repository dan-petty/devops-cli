"""A refine round whose stages exchange files, as the containers of the refine unit do (#10265).

The refine tests run each round this way: every value that a phase gives the next one goes through
JSON, a stage that asks a model can open no roadmap and no GitHub session, and the caps of the unit
hold for the writes of each result. These tests run the stages, not the phases, and the capped
store here is one that this module makes. `test_roadmap_refine_phases.py` runs the phases with
`RefineUnit`, and it proves that `read` and `publish` write through their own capped store.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

from pydantic import TypeAdapter

from devops_cli.roadmap.agent_run import ensure_agent_run_context
from devops_cli.roadmap.checkout import CheckoutJob, run_attempt
from devops_cli.roadmap.git_blob import BlobReader
from devops_cli.roadmap.intake.intake_replay import IntakeAnswers, IntakeSnapshot
from devops_cli.roadmap.phases.names import RefinePhase
from devops_cli.roadmap.refine import refine, refine_phases
from devops_cli.roadmap.refine.refine import (
    RefinedItem,
    RoundDecision,
    RoundDraft,
    RoundInput,
    RoundReview,
)
from devops_cli.roadmap.refine.unit_writes import UnitWrites
from tests.support.roadmap_refine import REPO


class RefineUnit:
    """The unit of one item: `run` runs the command of a phase on the run folder of the unit."""

    def __init__(self, cli: Callable[..., Any], source: Path, folder: Path, item: int) -> None:
        self._cli, self._source, self.folder, self.item = cli, source, folder, item

    def command(self, *extra: str) -> list[str]:
        argv = ["roadmap", "refine", "--repo", REPO, "--source", str(self._source)]
        return [*argv, "--job-item", str(self.item), "--confirm", *extra]

    def run(self, phase: RefinePhase) -> Any:
        return self._cli(self.command("--phase", phase, "--work", str(self.folder)))

    def run_all(self, phases: Sequence[RefinePhase] = tuple(RefinePhase)) -> list[int]:
        return [self.run(phase).exit_code for phase in phases]


def through_json[T](kind: type[T] | Any, value: T) -> T:
    """`value` as the next phase reads it from its file."""
    adapter: TypeAdapter[T] = TypeAdapter(kind)
    return adapter.validate_json(adapter.dump_json(value))


@contextmanager
def no_github() -> Iterator[None]:
    """A model phase: it holds no GitHub credential, so an open of a store or a session fails."""

    def refused(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("A model phase of refine opened GitHub")

    with (
        mock.patch("devops_cli.roadmap.stores.store.get_roadmap_store", refused),
        mock.patch("devops_cli.roadmap.refine.refine.get_roadmap_store", refused),
        mock.patch("devops_cli.github.session.get_github_session", refused),
    ):
        yield


def refine_one_item_on_files(
    store: Any,
    item: Any,
    *,
    repo: str,
    source: Path,
    sha: str,
    client: Any,
    verifier: Callable[[], Any],
    web: Any = None,
    investigator: Any = None,
    max_context_tokens: int,
    intake_model: Any = None,
    frames: Mapping[str, Any] | None = None,
    graph: Any = None,
    actor: str | None = None,
    open_numbers: Any = None,
    begin_work: Any = None,
    all_comments: Any = None,
    tracked_paths: Any = None,
    reads: Any = None,
) -> RefinedItem:
    """`refine.refine_one_item` with a file between each two stages."""
    reads = refine.blocker_reads() if reads is None else reads
    comments_of = refine.cached_comments_reader(store, all_comments)
    files = BlobReader(source, sha)
    read = refine.read_round(
        store,
        item,
        repo=repo,
        source=source,
        sha=sha,
        web=web or refine.WebSearch(),
        max_context_tokens=max_context_tokens,
        frames=frames or {},
        actor=actor,
        comments_of=comments_of,
        reads=reads,
        files=files,
    )
    if isinstance(read, RefinedItem):
        return through_json(RefinedItem, read)
    round_ = through_json(RoundInput, read)
    with ensure_agent_run_context("refine", item.number, run_attempt(item, CheckoutJob.REFINE)):
        with no_github():
            draft = through_json(
                RoundDraft,
                refine.draft_round(
                    round_, source=source, client=client, investigator=investigator, files=files
                ),
            )
        decided = refine.decide_round(
            store,
            round_,
            draft,
            source=source,
            graph=graph,
            open_numbers=open_numbers,
            begin_work=begin_work,
            comments_of=comments_of,
            tracked_paths=tracked_paths,
            reads=reads,
            files=files,
        )
        if isinstance(decided, RefinedItem):
            return through_json(RefinedItem, decided)
        decision = through_json(RoundDecision, decided)
        snapshots = through_json(
            dict[str, IntakeSnapshot],
            refine_phases.intake_snapshots(store, decision.parts, repo=repo),
        )
        with no_github():
            review = through_json(
                RoundReview,
                refine.review_round(
                    round_, decision, source=source, verifier=verifier, files=files
                ),
            )
            answers = through_json(
                list[IntakeAnswers],
                []
                if review.findings
                else refine_phases.intake_answers(decision.parts, snapshots, intake_model),
            )
        return refine.finish_round(
            store,
            round_,
            draft,
            decision,
            review,
            source=source,
            frames=frames or {},
            plan_part=refine_phases.replay_planner(snapshots, answers),
            service_repos=reads.service_repos,
            files=files,
        )


_APPLY_RESULT = refine._apply_result


def apply_result_of_unit(store: Any, result: Any, **kwargs: Any) -> Any:
    """`refine._apply_result` through a capped store, so each result of these tests shows that the
    caps are high enough for its writes."""
    unit = UnitWrites(store, result.item.number)
    for deferral in getattr(result, "deferred", ()):
        foreign = deferral.part.repository
        target: Any = unit.of_repository(foreign) if foreign else unit
        for decision in deferral.plan.decisions:
            if decision.subject.number is not None:
                target.adopt(decision.subject.number)
    return _APPLY_RESULT(unit, result, **kwargs)
