"""The report of the Jev shadow records (#4395): the records of the job record joined with the
final labels of the issues, with no model request."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.roadmap.intake.intake_jev_shadow import ShadowIntakeModel
from devops_cli.roadmap.jev_shadow_report import (
    BANDS,
    _band,
    observed_issues,
    render_report,
    report_of,
)
from devops_cli.roadmap.stores.store import CloseReason, GitHubState, IntakeRecordKey, ItemField
from tests.support.roadmap_intake import FakeModel, Roadmap

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.fakes.jev import JevFake

HIGH, LOW = 2, 0


def _shadow(roadmap: Roadmap, jev: JevFake) -> None:
    roadmap.run(ShadowIntakeModel(FakeModel(topics=("embeddings",)), jev.model))


def _person_sets(roadmap: Roadmap, number: int, field: ItemField, value: str) -> None:
    roadmap.person.set_field(roadmap.item(number), field, value)


def test_the_report_counts_agreement_and_accuracy_against_the_final_labels(
    roadmap: Roadmap, jev: JevFake
) -> None:
    """The triage model says Medium. Jev says High for #a and Low for #b. A person sets High on
    #a and leaves #b: Jev is right on #a only, and triage on #b only."""
    jev.picks = {"value": HIGH}
    first = roadmap.issue("Cache embeddings")
    _shadow(roadmap, jev)
    jev.picks = {"value": LOW}
    second = roadmap.issue("Keep vectors")
    _shadow(roadmap, jev)
    _person_sets(roadmap, first, ItemField.VALUE, "High")

    stats = report_of(roadmap.store.issues()).fields["value"]

    assert (stats.records, stats.agree, stats.judged) == (2, 0, 2)
    assert (stats.jev_right, stats.triage_right) == (1, 1)
    assert (stats.only_jev, stats.only_triage) == (1, 1)
    assert second > first


def test_the_report_sorts_the_answers_of_jev_into_the_bands_of_its_probability(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.confidence = 0.9
    jev.picks = {"value": 1}
    roadmap.issue("Cache embeddings")
    _shadow(roadmap, jev)

    bands = report_of(roadmap.store.issues()).fields["value"].bands

    assert bands[len(BANDS) - 1] == [1, 1]
    assert sum(total for total, _ in bands) == 1


def test_an_issue_with_no_final_label_for_a_field_is_not_judged_for_it(
    roadmap: Roadmap, jev: JevFake
) -> None:
    number = roadmap.issue("Cache embeddings")
    _shadow(roadmap, jev)
    roadmap.person.set_field(roadmap.item(number), ItemField.VALUE, None)

    stats = report_of(roadmap.store.issues()).fields["value"]

    assert (stats.records, stats.judged) == (1, 0)


def test_the_duplicate_flags_are_counted_against_the_issues_closed_as_a_duplicate(
    roadmap: Roadmap, jev: JevFake
) -> None:
    first = roadmap.issue("Cache embeddings")
    second = roadmap.issue("Keep embeddings cached")
    jev.picks = {f"duplicate_of_{first}": 0.95}
    triage = FakeModel(topics=("embeddings",))
    roadmap.run(ShadowIntakeModel(triage, jev.model))
    roadmap.store.close(second, CloseReason.DUPLICATE, comment=None)

    duplicate = report_of(roadmap.store.issues()).duplicate

    assert (duplicate.records, duplicate.jev_flags, duplicate.triage_flags) == (1, 1, 0)
    assert (duplicate.closed, duplicate.jev_flags_closed, duplicate.triage_flags_closed) == (
        1,
        1,
        0,
    )


def test_a_mark_that_cannot_be_read_is_counted_and_skipped(roadmap: Roadmap, jev: JevFake) -> None:
    number = roadmap.issue("Cache embeddings")
    _shadow(roadmap, jev)
    roadmap.store.set_marks(roadmap.item(number), {IntakeRecordKey.JEV_SHADOW: "not json"})

    observed, unreadable = observed_issues(roadmap.store.issues())

    assert (observed, unreadable) == ([], 1)


@pytest.mark.parametrize("probability", [1.5, -0.1])
def test_a_mark_with_a_probability_out_of_range_is_counted_and_skipped(
    roadmap: Roadmap, probability: float
) -> None:
    bad = roadmap.issue("Cache embeddings")
    good = roadmap.issue("Pin the base image")
    mark = '{"at":"2026-11-10T12:00:00Z","answers":{"priority":["P1-High",%s,"P2-Medium"]}}'
    ok = mark % "0.8"
    roadmap.store.set_marks(roadmap.item(bad), {IntakeRecordKey.JEV_SHADOW: mark % probability})
    roadmap.store.set_marks(roadmap.item(good), {IntakeRecordKey.JEV_SHADOW: ok})

    observed, unreadable = observed_issues(roadmap.store.issues())

    assert ([each.number for each in observed], unreadable) == ([good], 1)


def test_a_probability_of_one_is_in_the_last_band() -> None:
    assert _band(1.0) == len(BANDS) - 1


def test_an_open_issue_without_a_record_is_not_listed(roadmap: Roadmap) -> None:
    roadmap.issue("Cache embeddings", state=GitHubState.OPEN)

    assert report_of(roadmap.store.issues()).issues == 0


def test_the_text_names_each_field_and_the_caveat(roadmap: Roadmap, jev: JevFake) -> None:
    roadmap.issue("Cache embeddings")
    _shadow(roadmap, jev)

    text = render_report(report_of(roadmap.store.issues()))

    for name in ("type", "value", "effort"):
        assert f"- {name}: 1 record(s)" in text
    assert "only Jev" in text
    assert "Duplicate flags: 0 record(s)" in text


def test_the_text_with_no_record_says_how_a_record_starts(roadmap: Roadmap) -> None:
    text = render_report(report_of(roadmap.store.issues()))

    assert "roadmap.intake.jev to shadow" in text


class _CompareFake:
    def __init__(self) -> None:
        self.closing: dict[int, int | None] = {}
        self.pulls: dict[int, Any] = {}
        self.compares: dict[tuple[str, str], Any] = {}

    def get_closing_pull(self, repo: str, number: int) -> int | None:
        return self.closing.get(number)

    def get_pull(self, repo: str, number: int) -> Any:
        return self.pulls[number]

    def get_compare_files(self, repo: str, base: str, head: str) -> Any:
        return self.compares[(base, head)]


def _shadow_effort_mark(jev_eff: str, prob: float, triage_eff: str, prio: str = "P2-Medium") -> str:
    return (
        '{"at":"2026-11-10T12:00:00Z","answers":{'
        f'"priority":["{prio}",0.8,"P2-Medium"],'
        f'"effort":["{jev_eff}",{prob},"{triage_eff}"]}}}}'
    )


def _seed_closed_signal(
    roadmap: Roadmap, client: _CompareFake, changes_per_item: list[int]
) -> list[int]:
    from devops_cli.github.client import CommitRef, CompareFiles, PullRequest, PullRequestFile
    from devops_cli.roadmap.implement.implement_trace import ImplementTrace
    from devops_cli.roadmap.stores.store import ImplementRecordKey

    seeded: list[int] = []
    for idx, chg in enumerate(changes_per_item, start=1):
        num = roadmap.issue(f"Issue {idx}", state=GitHubState.CLOSED)
        jev_eff = "Low" if chg <= 25 else "High"
        mark = _shadow_effort_mark(jev_eff, 0.85, "Medium")
        roadmap.store.set_marks(roadmap.item(num), {IntakeRecordKey.JEV_SHADOW: mark})
        if chg == 150:
            trace = ImplementTrace(step="group 1")
            trace.model_call("m", 10, 5, 3600.0)
            roadmap.store.set_marks(roadmap.item(num), {ImplementRecordKey.TRACE: trace.encode()})
        pr_num = 100 + idx
        client.closing[num] = pr_num
        client.pulls[pr_num] = PullRequest(
            title=f"PR {idx}",
            head=CommitRef(sha=f"head-{idx}", ref="topic"),
            base=CommitRef(sha=f"base-{idx}", ref="main"),
            merged=True,
        )
        files = [PullRequestFile(filename="a.py", status="modified", additions=chg, changes=chg)]
        if chg == 150:
            files = [
                PullRequestFile(filename="a.py", status="modified", additions=100, changes=100),
                PullRequestFile(filename="b.py", status="modified", additions=50, changes=50),
                PullRequestFile(filename="c.py", status="modified", additions=0, changes=0),
                PullRequestFile(filename="d.py", status="modified", additions=0, changes=0),
            ]
        client.compares[("main", f"head-{idx}")] = CompareFiles(
            files=files, truncated=False, merge_base="main"
        )
        seeded.append(num)
    return seeded


def test_effort_signal_reads_merged_pr_compare_files_and_trace_seconds(
    roadmap: Roadmap,
) -> None:
    from devops_cli.github.client import CommitRef, CompareFiles, PullRequest, PullRequestFile

    client = _CompareFake()
    items = _seed_closed_signal(roadmap, client, [10, 20, 150, 200, 300, 400])
    no_pr = roadmap.issue("No PR", state=GitHubState.CLOSED)
    roadmap.store.set_marks(
        roadmap.item(no_pr), {IntakeRecordKey.JEV_SHADOW: _shadow_effort_mark("Low", 0.8, "Low")}
    )
    trunc = roadmap.issue("Truncated compare", state=GitHubState.CLOSED)
    roadmap.store.set_marks(
        roadmap.item(trunc), {IntakeRecordKey.JEV_SHADOW: _shadow_effort_mark("High", 0.8, "High")}
    )
    client.closing[trunc] = 999
    client.pulls[999] = PullRequest(
        title="Huge PR",
        head=CommitRef(sha="head-trunc", ref="big"),
        base=CommitRef(sha="base-trunc", ref="main"),
        merged=True,
    )
    client.compares[("main", "head-trunc")] = CompareFiles(
        files=[PullRequestFile(filename="x.py", status="modified", additions=10, changes=10)],
        truncated=True,
        merge_base="main",
    )

    rep = report_of(roadmap.store.issues(), repo="example/roadmap", client=client, seed=5274)
    text = render_report(rep)

    assert rep.effort is not None
    assert (rep.effort.signals, rep.effort.no_signal) == (6, 2)
    third = next(e for e in rep.effort.entries if e.number == items[2])
    assert (third.changed_lines, third.changed_files, third.trace_seconds) == (150, 4, 3600.0)
    assert ("not met" in text, "100" in text, "- priority: 8 record(s)" in text) == (
        True,
        True,
        True,
    )


def test_effort_signal_fits_halves_and_loads_saved_edges(roadmap: Roadmap, tmp_path: Path) -> None:
    from devops_cli.roadmap.jev_shadow_report import (
        EFFORT_SIGNAL_EDGES,
        EffortSignalEdges,
        load_effort_signal_edges,
        save_effort_signal_edges,
    )

    client = _CompareFake()
    _seed_closed_signal(roadmap, client, [10, 20, 150, 200, 300, 400])
    rep = report_of(roadmap.store.issues(), repo="example/roadmap", client=client, seed=5274)

    assert rep.effort is not None
    assert rep.effort.halves is not None
    ab, ba = rep.effort.halves
    assert ab.cases + ba.cases == 6

    edges_path = tmp_path / "edges.json"
    saved = EffortSignalEdges(
        step="intake.effort_signal",
        model="changed_lines",
        fitted="2026-11-29",
        cases=6,
        seed=5274,
        low_edge=25.0,
        high_edge=200.0,
    )
    save_effort_signal_edges(saved, path=edges_path)
    loaded = load_effort_signal_edges(path=edges_path)
    rep_saved = report_of(
        roadmap.store.issues(), repo="example/roadmap", client=client, edges=loaded
    )
    assert rep_saved.effort is not None
    assert (
        loaded.low_edge,
        loaded.high_edge,
        loaded.cases,
        loaded.seed,
        rep_saved.effort.halves,
        EFFORT_SIGNAL_EDGES.name,
    ) == (25.0, 200.0, 6, 5274, None, "effort_signal_edges.json")
