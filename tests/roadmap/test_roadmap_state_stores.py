"""Tests for Valkey-backed schedule, intake, release, and failure stores (#4565)."""

from __future__ import annotations

import fnmatch
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions import SharedStateUnavailableError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_secrets import ROADMAP_STATE_VALKEY_ACL_TEMPLATE
from devops_cli.roadmap import run as roadmap_run
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.implement.consecutive_failures import ConsecutiveFailures
from devops_cli.roadmap.intake.intake import (
    IntakeDecision,
    IntakePlan,
    IntakeRecord,
    Outcome,
    Subject,
)
from devops_cli.roadmap.release_comments import (
    ReleaseFlags,
    ReleaseLedger,
    comment_releases,
    marker,
)
from devops_cli.roadmap.release_feed import ReleaseInfo
from devops_cli.roadmap.state_stores import (
    ConsecutiveFailure,
    IntakeRecordStore,
    ReleaseLedgerStore,
    ScheduleStore,
    read_consecutive_failure,
    write_consecutive_failure,
)
from devops_cli.roadmap.stores.store import ItemField, item_of
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on

REPO = "example/app"
NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


class _StubReleaseFeed:
    def __init__(self, releases: list[ReleaseInfo], issues: dict[str, tuple[int, ...]]) -> None:
        self._releases = releases
        self._issues = issues

    def releases(self, limit: int) -> list[ReleaseInfo]:
        return self._releases[:limit]

    def closed_issues(self, release: ReleaseInfo) -> tuple[int, ...]:
        return self._issues.get(release.tag, ())


def test_schedule_store_hset_keeps_both_rows_and_writes_no_file(tmp_path: Path) -> None:
    """Two writers recording different rows in `roadmap:v1:sched:<repo>` lose no field and write
    no local `schedule.json` while Valkey answers (#4565)."""
    server = FakeServer()
    client_a = valkey_client_on(server)
    client_b = valkey_client_on(server)
    local_file = tmp_path / "schedule.json"

    ScheduleStore(client=client_a).record_success(REPO, "intake", NOW, local_file)
    ScheduleStore(client=client_b).record_success(
        REPO, "refine", NOW + timedelta(minutes=5), local_file
    )

    loaded = ScheduleStore(client=client_a).read(REPO, local_file)
    assert loaded == {"intake": NOW, "refine": NOW + timedelta(minutes=5)}
    assert not local_file.exists()

    key = RepoRef(REPO).valkey_key("sched")
    raw = FakeValkey(server=server, decode_responses=True).hgetall(key)
    assert set(raw.keys()) == {"intake", "refine"}


def test_schedule_store_treats_bad_or_missing_field_as_miss_and_ignores_old_file(
    tmp_path: Path,
) -> None:
    """Bad ISO text, missing fields, and missing hash are misses; existing local file is ignored
    while Valkey answers (#4565)."""
    server = FakeServer()
    client = valkey_client_on(server)
    local_file = tmp_path / "schedule.json"
    local_file.write_text(json.dumps({"intake": NOW.isoformat()}), encoding="utf-8")

    # Missing hash -> first run, does not import old local file
    assert ScheduleStore(client=client).read(REPO, local_file) == {}

    key = RepoRef(REPO).valkey_key("sched")
    FakeValkey(server=server, decode_responses=True).hset(
        key, mapping={"intake": "not-a-time", "stage": NOW.isoformat()}
    )
    loaded = ScheduleStore(client=client).read(REPO, local_file)
    assert loaded == {"stage": NOW}
    assert "intake" not in loaded
    assert "refine" not in loaded


def test_cache_stores_fall_back_to_local_files_when_valkey_is_unreachable(tmp_path: Path) -> None:
    """Schedule, intake, and release cache keys fall back to local files when Valkey raises
    `ValkeyConnectionError` (#4565)."""
    server = FakeServer()
    client = valkey_client_on(server)
    server.connected = False

    sched_path = tmp_path / "schedule.json"
    sched = ScheduleStore(client=client)
    sched.record_success(REPO, "intake", NOW, sched_path)
    assert sched_path.exists()
    assert sched.read(REPO, sched_path) == {"intake": NOW}

    intake_path = tmp_path / "intake.json"
    intake_store = IntakeRecordStore(client=client)
    record = IntakeRecord(pending=True, newest=42)
    intake_store.write(REPO, record, intake_path)
    assert intake_path.exists()
    assert intake_store.read(REPO, intake_path) == record

    release_path = tmp_path / "release_comments.json"
    rel_store = ReleaseLedgerStore(client=client)
    ledger = ReleaseLedger(releases={"v1.0.0": ReleaseFlags(released=True, live=False, at=NOW)})
    rel_store.write(REPO, ledger, release_path, now=NOW)
    assert release_path.exists()
    assert rel_store.read(REPO, release_path).releases["v1.0.0"].released is True


def test_intake_record_store_writes_one_json_key_and_replays_unplaced_entries(
    tmp_path: Path,
) -> None:
    """`IntakeRecordStore` writes one JSON string to `roadmap:v1:intake:<repo>`, writes no file,
    and replay places unplaced decided entries with zero model calls (#4565)."""
    server = FakeServer()
    client = valkey_client_on(server)
    local_file = tmp_path / "intake.json"
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("feat(cli): unplaced candidate", labels=())
    issue = next(i for i in store.issues() if i.number == issue_num)
    item = item_of(issue)

    candidate = Subject(
        number=issue_num,
        title=item.title,
        body=item.body,
        labels=(),
        item=item,
        updated_at=NOW,
    )
    decision = IntakeDecision(
        subject=candidate,
        outcome=Outcome.PLACE,
        reason="clear feature",
        labels=("type/feature",),
        fields=((ItemField.STATUS, "New"), (ItemField.EFFORT, "Low")),
        priority="P2-Medium",
    )
    plan = IntakePlan(decisions=(decision,), fresh_left=True)
    record = IntakeRecord().after(plan, NOW, newest=issue_num)

    # Record wrote unplaced decision before placements ran
    assert record.pending is True
    assert record.waiting[issue_num].placed is False
    assert record.waiting[issue_num].placement is not None

    intake_store = IntakeRecordStore(client=client)
    intake_store.write(REPO, record, local_file)
    assert not local_file.exists()

    key = RepoRef(REPO).valkey_key("intake")
    raw = FakeValkey(server=server, decode_responses=True).get(key)
    assert raw is not None
    assert intake_store.read(REPO, local_file) == record

    # Simulate restart after crash before placement: model must NOT be called
    class _FailIfCalledModel:
        def decide(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("model must not be called when replaying unplaced placements")

    from devops_cli.roadmap.steps.intake import run_intake_step

    outcome = run_intake_step(
        store,
        repo=REPO,
        repo_dir=tmp_path,
        now=NOW + timedelta(minutes=1),
        model=_FailIfCalledModel(),  # type: ignore[arg-type]
        valkey_client=client,
    )
    assert outcome is not None
    placed_item = store.item(issue_num)
    assert placed_item is not None
    assert "type/feature" in placed_item.labels
    assert placed_item.priority == "P2-Medium"

    reloaded = intake_store.read(REPO, local_file)
    assert reloaded.waiting[issue_num].placed is True
    assert reloaded.waiting[issue_num].placement is None
    assert not local_file.exists()


def test_release_ledger_prunes_tags_older_than_90_days_and_checks_marker(tmp_path: Path) -> None:
    """`ReleaseLedgerStore` writes `<tag>:released`, `<tag>:live`, `<tag>:at` to
    `roadmap:v1:release:<repo>`, deletes tags older than 90 days via HDEL, and empty ledger with
    existing marker posts no second comment (#4565)."""
    server = FakeServer()
    client = valkey_client_on(server)
    local_file = tmp_path / "release_comments.json"
    key = RepoRef(REPO).valkey_key("release")
    old_at = NOW - timedelta(days=91)
    FakeValkey(server=server, decode_responses=True).hset(
        key,
        mapping={
            "v0.1.0:released": "1",
            "v0.1.0:live": "1",
            "v0.1.0:at": old_at.isoformat(),
        },
    )

    rel_store = ReleaseLedgerStore(client=client)
    ledger = rel_store.read(REPO, local_file)
    assert "v0.1.0" in ledger.releases
    ledger.releases["v0.2.0"] = ReleaseFlags(released=True, live=False, at=NOW)
    rel_store.write(REPO, ledger, local_file, now=NOW)

    raw = FakeValkey(server=server, decode_responses=True).hgetall(key)
    assert "v0.1.0:released" not in raw
    assert "v0.1.0:live" not in raw
    assert "v0.1.0:at" not in raw
    assert raw["v0.2.0:released"] == "1"
    assert raw["v0.2.0:live"] == "0"
    assert raw["v0.2.0:at"] == NOW.isoformat()
    assert not local_file.exists()

    # Empty Valkey ledger + existing marker comment -> posts no second comment
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("feat(cli): shipped")
    tag = "v0.3.0"
    store.comment(issue_num, f"{marker(tag, 'released')}\nAlready posted")
    before_count = len(store.comments_on(issue_num))
    release = ReleaseInfo(
        tag=tag,
        url="https://example.com/releases/v0.3.0",
        published_at=NOW - timedelta(hours=1),
        draft=False,
        prerelease=False,
        body="",
    )
    comment_releases(
        store,
        _StubReleaseFeed([release], {tag: (issue_num,)}),  # type: ignore[arg-type]
        ledger_path=local_file,
        now=NOW,
        repo=REPO,
        valkey_client=client,
    )
    assert len(store.comments_on(issue_num)) == before_count
    assert not local_file.exists()


def test_failure_ledger_and_consecutive_failures_in_valkey_and_fail_closed(tmp_path: Path) -> None:
    """`FailureLedger` counts items independently via HINCRBY in `roadmap:v1:failures:<repo>`,
    keeps cause and retry time, `ConsecutiveFailures` uses field `consecutive`, and both fail
    closed with `SharedStateUnavailableError` without writing local files (#4565)."""
    server = FakeServer()
    client_a = valkey_client_on(server)
    client_b = valkey_client_on(server)
    ledger_file = tmp_path / "service-failures.json"
    consec_file = tmp_path / "service-consecutive-failures.json"

    ledger_a = roadmap_run.FailureLedger(limit=2, record=ledger_file, client=client_a)
    ledger_b = roadmap_run.FailureLedger(limit=2, record=ledger_file, client=client_b)

    assert (
        ledger_a.failed(REPO, "refine", "digest-a", FailureClass.PROVIDER.value, NOW, item=10) == 1
    )
    assert (
        ledger_a.failed(REPO, "refine", "digest-a", FailureClass.PROVIDER.value, NOW, item=10) == 2
    )
    assert ledger_b.failed(REPO, "refine", "digest-b", FailureClass.TEST.value, NOW, item=20) == 1
    assert not ledger_file.exists()

    key = RepoRef(REPO).valkey_key("failures")
    raw = FakeValkey(server=server, decode_responses=True).hgetall(key)
    assert raw["refine:10"] == "2"
    assert raw["refine:10:key"] == "digest-a"
    assert raw["refine:10:cause"] == FailureClass.PROVIDER.value
    assert "refine:10:retry" in raw
    assert ledger_b.suspended(REPO, "refine", "digest-a", NOW + timedelta(seconds=1), item=10)

    # Succeeding item 10 clears only item 10; item 20 stays
    ledger_a.succeeded(REPO, "refine", item=10)
    raw_after = FakeValkey(server=server, decode_responses=True).hgetall(key)
    assert "refine:10" not in raw_after
    assert "refine:10:key" not in raw_after
    assert raw_after["refine:20"] == "1"
    assert raw_after["refine:20:key"] == "digest-b"

    # Consecutive failures in `consecutive` field of the same hash
    consec = ConsecutiveFailures(record=consec_file, client=client_a)
    assert consec.failed(REPO, FailureClass.TEST.value) == 1
    assert consec.failed(REPO, FailureClass.TEST.value) == 2
    assert consec.failed(REPO, FailureClass.PROVIDER.value) == 1
    assert not consec_file.exists()
    raw_consec = json.loads(
        FakeValkey(server=server, decode_responses=True).hget(key, "consecutive")
    )
    assert (raw_consec["class"], raw_consec["count"]) == (FailureClass.PROVIDER.value, 1)

    # Fail closed on Valkey outage
    server.connected = False
    with pytest.raises(SharedStateUnavailableError) as exc_info:
        ledger_a.failed(REPO, "refine", "digest-c", FailureClass.PROVIDER.value, NOW)
    assert exc_info.value.exit_code == 75
    assert not ledger_file.exists()

    with pytest.raises(SharedStateUnavailableError) as exc_info2:
        consec.failed(REPO, FailureClass.PROVIDER.value)
    assert exc_info2.value.exit_code == 75
    assert not consec_file.exists()


def test_the_consecutive_record_keeps_its_times_and_its_digest() -> None:
    """The hold of the implement lane is in the one record of the count (#11389)."""
    client = valkey_client_on(FakeServer())
    written = ConsecutiveFailure(
        "job_start_failed", 3, NOW, NOW - timedelta(minutes=5), "sha256:" + "a" * 64
    )

    write_consecutive_failure(client, REPO, written)

    assert read_consecutive_failure(client, REPO) == written


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        pytest.param(
            '{"class": "types", "count": 2}', ConsecutiveFailure("types", 2), id="earlier-release"
        ),
        pytest.param('{"class": "types"}', None, id="no-count"),
        pytest.param("no JSON", None, id="no-json"),
    ],
)
def test_a_consecutive_record_that_another_release_wrote(
    raw: str, expected: ConsecutiveFailure | None
) -> None:
    """A record of an earlier release has no time and no digest, and holds nothing (#11389)."""
    server = FakeServer()
    client = valkey_client_on(server)
    FakeValkey(server=server).hset(RepoRef(REPO).valkey_key("failures"), "consecutive", raw)

    assert read_consecutive_failure(client, REPO) == expected
    assert ConsecutiveFailures(client=client).hold(REPO) is None


def test_old_file_helpers_and_due_marks_are_removed_from_run_module() -> None:
    """`roadmap.run` holds no old file-helper attributes and writes no due marks (#4565)."""
    for removed in (
        "_SCHEDULE_LOCK",
        "_read_schedule",
        "_write_schedule",
        "read_intake_record",
        "_write_intake_record",
        "_stamp_stage_due",
    ):
        assert not hasattr(roadmap_run, removed), f"roadmap.run still defines {removed}"


def test_acl_template_grants_each_writer_only_its_key_kinds_without_wildcard() -> None:
    """Each key kind built via `RepoRef.valkey_key` matches its writer's ACL patterns, and no user
    holds `~roadmap:v1:*` (#4565)."""
    rendered = ROADMAP_STATE_VALKEY_ACL_TEMPLATE.format(
        brain="b", brainmcp="bm", agent="a", metrics="m", router="r", sweep="s"
    )
    user_patterns: dict[str, list[str]] = {}
    for line in rendered.splitlines():
        tokens = line.split()
        if len(tokens) >= 2 and tokens[0] == "user":
            user_patterns[tokens[1]] = [tok for tok in tokens if tok.startswith("~")]

    for user in ("router", "sweep"):
        assert "~roadmap:v1:*" not in user_patterns[user]

    ref = RepoRef(REPO)
    expected_writers = {
        "sched": ("router", "sweep"),
        "intake": ("router", "sweep"),
        "release": ("router", "sweep"),
        "failures": ("router", "sweep"),
        "lock:record": ("router", "sweep"),
        "item": ("router", "sweep"),
        "items": ("router", "sweep"),
        "run": ("router", "sweep"),
        "runs": ("router", "sweep"),
    }
    for kind, writers in expected_writers.items():
        if kind in {"lock:record", "item", "run"}:
            key = ref.valkey_key(kind, "1")
        else:
            key = ref.valkey_key(kind)
        for writer in writers:
            patterns = [pat.removeprefix("~") for pat in user_patterns[writer]]
            assert any(fnmatch.fnmatch(key, pat) for pat in patterns), (
                f"ACL user {writer} lacks pattern matching {key}"
            )
