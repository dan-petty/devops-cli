"""Shared check-out, check-in, and poll recovery (#5524)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import (
    CONST_K8S_REASON_EVICTED,
    CONST_K8S_REASON_OOM_KILLED,
    CONST_ROADMAP_OWNER_AGENT,
    CONST_ROADMAP_OWNER_HUMAN,
    CONST_ROADMAP_OWNER_SERVICE,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import (
    JOB_NAME_LABEL,
    JOB_NAME_LABEL_VALUE,
    JOB_POD_SELECTOR_LABEL,
    stage_job_labels,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap import alternatives as alt_mod
from devops_cli.roadmap.alternatives import AlternativesWriter, plan_alternatives
from devops_cli.roadmap.checkout import (
    CHECKOUT_KEYS,
    CheckoutJob,
    check_in,
    check_out,
    recover_checkouts,
)
from devops_cli.roadmap.intake.intake import apply_intake, plan_intake
from devops_cli.roadmap.phase import find_running_units
from devops_cli.roadmap.refine.refine import (
    JudgeVerdict,
    RefineWriter,
    WebSearch,
    plan_refine,
)
from devops_cli.roadmap.stage.stage_submit import run_stage_round
from devops_cli.roadmap.status_sync import job_holds
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    ImplementRecordKey,
    IntakeRecordKey,
    ItemField,
    RefineRecordKey,
    StageRecordKey,
)
from devops_cli.roadmap.trust import bot_logins
from tests.support.fakes.kubernetes import pod, status, terminated
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_intake import LABELS_YML
from tests.support.roadmap_intake import FakeModel as FakeIntakeModel
from tests.support.roadmap_refine import PLACED, READY
from tests.support.roadmap_stage import STAGE_REPO, StageRepo

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.kubernetes import FakeCluster
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = STAGE_REPO
JOBS = ("batch", "v1", "jobs")
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _listed_job(
    name: str,
    item: int,
    *conditions: str,
    reason: str = "",
    message: str = "",
) -> dict[str, Any]:
    return {
        "metadata": {
            "name": name,
            "namespace": "devops",
            "labels": {
                JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
                **stage_job_labels(RepoRef(REPO), item),
            },
        },
        "status": {
            "conditions": [
                {"type": kind, "status": "True", "reason": reason, "message": message}
                for kind in conditions
            ]
        },
    }


def job_keys(job: CheckoutJob) -> Any:
    return CHECKOUT_KEYS[job]


def _check_in_result(item_record: dict[str, str]) -> dict[str, Any]:
    raw = item_record.get(RefineRecordKey.JOB_RESULT)
    assert raw is not None
    data: dict[str, Any] = json.loads(raw)
    return data


def test_check_out_writes_job_at_and_deadline_before_first_work_write() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue("fix(ci): slow job", fields={**PLACED, ItemField.STATUS: "New"})

    unit = check_out(
        store,
        num,
        CheckoutJob.REFINE,
        repo=REPO,
        unit="refine-unit-1",
        deadline=NOW + timedelta(minutes=30),
        now=NOW,
    )
    writes = [w for w in store.job_writes() if w.number == num]
    item = store.item(num)
    assert item is not None
    assert (
        unit,
        item.owner,
        item.job_record[RefineRecordKey.JOB],
        item.job_record[RefineRecordKey.JOB_AT],
        item.job_record[RefineRecordKey.JOB_DEADLINE],
        [w.key for w in writes[:3]],
    ) == (
        "refine-unit-1",
        None,
        "refine-unit-1",
        NOW.isoformat(),
        (NOW + timedelta(minutes=30)).isoformat(),
        [
            RefineRecordKey.JOB.value,
            RefineRecordKey.JOB_AT.value,
            RefineRecordKey.JOB_DEADLINE.value,
        ],
    )


def test_check_in_only_writes_result_and_clears_for_own_unit() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue("fix(ci): check in", fields={**PLACED, ItemField.STATUS: "New"})
    check_out(
        store,
        num,
        CheckoutJob.REFINE,
        repo=REPO,
        unit="refine-unit-own",
        deadline=NOW + timedelta(minutes=30),
        now=NOW,
    )

    foreign = check_in(
        store,
        num,
        CheckoutJob.REFINE,
        unit="refine-unit-stale",
        result="done",
        now=NOW + timedelta(minutes=5),
    )
    after_foreign = store.item(num)
    assert after_foreign is not None
    assert (
        foreign,
        after_foreign.job_record.get(RefineRecordKey.JOB),
        after_foreign.job_record.get(RefineRecordKey.JOB_RESULT),
    ) == (None, "refine-unit-own", None)

    own = check_in(
        store,
        num,
        CheckoutJob.REFINE,
        unit="refine-unit-own",
        result="done",
        now=NOW + timedelta(minutes=6),
    )
    after_own = store.item(num)
    assert after_own is not None
    assert (
        own,
        after_own.owner,
        after_own.job_record.get(RefineRecordKey.JOB),
        after_own.job_record.get(RefineRecordKey.JOB_AT),
        after_own.job_record.get(RefineRecordKey.JOB_DEADLINE),
        _check_in_result(dict(after_own.job_record))["result"],
    ) == ("done", None, None, None, None, "done")


@pytest.mark.parametrize(
    ("case", "job_builder", "pod_builder", "delta"),
    [
        ("gone", None, None, timedelta(minutes=1)),
        (
            "failed",
            lambda u, n: _listed_job(u, n, "Failed", reason="BackoffLimitExceeded"),
            None,
            timedelta(minutes=1),
        ),
        ("deadline", lambda u, n: _listed_job(u, n), None, timedelta(minutes=6)),
        (
            "evicted",
            lambda u, n: _listed_job(u, n),
            lambda u: pod(f"{u}-p1", "devops", phase="Failed", reason=CONST_K8S_REASON_EVICTED),
            timedelta(minutes=1),
        ),
        (
            "oom",
            lambda u, n: _listed_job(u, n),
            lambda u: pod(
                f"{u}-p1",
                "devops",
                phase="Failed",
                statuses=[status("agent", terminated(137, CONST_K8S_REASON_OOM_KILLED))],
            ),
            timedelta(minutes=1),
        ),
    ],
    ids=["gone", "failed", "deadline", "evicted", "oom"],
)
def test_poll_frees_stale_units_with_class_and_makes_next_job_due(
    cluster: FakeCluster,
    case: str,
    job_builder: Callable[[str, int], dict[str, Any]] | None,
    pod_builder: Callable[[str], Any] | None,
    delta: timedelta,
) -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue(f"fix(ci): {case}", fields={**PLACED, ItemField.STATUS: "New"})
    unit = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{num}-abcd"
    deadline = NOW
    check_out(
        store,
        num,
        CheckoutJob.REFINE,
        repo=REPO,
        unit=unit,
        deadline=deadline,
        now=NOW - timedelta(minutes=5),
    )
    if job_builder is not None:
        cluster.custom_objects.objects[JOBS] = [job_builder(unit, num)]
    if pod_builder is not None:
        cluster.core.answers["list_namespaced_pod"] = [pod_builder(unit)]

    recovered = recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=deadline + delta)
    after = store.item(num)
    assert after is not None
    assert (
        [(r.number, r.job, r.result) for r in recovered],
        after.owner,
        after.job_record.get(RefineRecordKey.JOB),
        _check_in_result(dict(after.job_record))["result"],
        find_running_units(REPO, ClusterJobs()),
    ) == (
        [(num, CheckoutJob.REFINE, case)],
        None,
        None,
        case,
        set(),
    )


@pytest.mark.parametrize(
    "job", [CheckoutJob.REFINE, CheckoutJob.INTAKE, CheckoutJob.ALTERNATIVES], ids=lambda j: j.value
)
def test_poll_keeps_in_process_check_out_with_no_job_until_its_deadline(
    cluster: FakeCluster, job: CheckoutJob
) -> None:
    """A round of the Service holds its units with no Job and no pod, so the poll row, which runs
    beside the round, frees a unit only after its deadline (#9167)."""
    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue("fix(ci): in process", fields={**PLACED, ItemField.STATUS: "New"})
    unit = f"devops-cli-{job.value}-{RepoRef(REPO).repo_label}-{num}-live"
    deadline = NOW + timedelta(minutes=10)
    check_out(store, num, job, repo=REPO, unit=unit, deadline=deadline, now=NOW)

    held = recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW + timedelta(minutes=9))
    after_held = store.item(num)
    assert after_held is not None
    kept = (held, after_held.job_record.get(job_keys(job).job))

    freed = recover_checkouts(
        store, repo=REPO, jobs=ClusterJobs(), now=deadline + timedelta(minutes=1)
    )
    after_freed = store.item(num)
    assert after_freed is not None
    assert (kept, [(r.number, r.job, r.result) for r in freed], after_freed.owner) == (
        ((), unit),
        [(num, job, "gone")],
        None,
    )


def test_poll_keeps_running_unit_within_deadline_and_retried_evicted_job(
    cluster: FakeCluster,
) -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    n_running = store.seed_issue("fix(ci): running", fields={**PLACED, ItemField.STATUS: "New"})
    n_retried = store.seed_issue("fix(ci): retried", fields={**PLACED, ItemField.STATUS: "New"})
    u_run = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{n_running}-1111"
    u_retry = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{n_retried}-2222"
    check_out(
        store,
        n_running,
        CheckoutJob.REFINE,
        repo=REPO,
        unit=u_run,
        deadline=NOW + timedelta(minutes=10),
        now=NOW,
    )
    check_out(
        store,
        n_retried,
        CheckoutJob.REFINE,
        repo=REPO,
        unit=u_retry,
        deadline=NOW + timedelta(minutes=10),
        now=NOW,
    )

    cluster.custom_objects.objects[JOBS] = [
        _listed_job(u_run, n_running),
        _listed_job(u_retry, n_retried),
    ]
    p_evicted = pod(f"{u_retry}-p1", "devops", phase="Failed", reason=CONST_K8S_REASON_EVICTED)
    p_evicted.metadata.labels = {JOB_POD_SELECTOR_LABEL: u_retry}
    p_active = pod(f"{u_retry}-p2", "devops", phase="Running")
    p_active.metadata.labels = {JOB_POD_SELECTOR_LABEL: u_retry}
    p_run = pod(f"{u_run}-p1", "devops", phase="Running")
    p_run.metadata.labels = {JOB_POD_SELECTOR_LABEL: u_run}
    cluster.core.answers["list_namespaced_pod"] = [p_evicted, p_active, p_run]

    # Within deadline + 4m59s (margin is 5 minutes), both stay checked out.
    recovered = recover_checkouts(
        store,
        repo=REPO,
        jobs=ClusterJobs(),
        now=NOW + timedelta(minutes=14, seconds=59),
    )
    i_run = store.item(n_running)
    i_retry = store.item(n_retried)
    assert i_run is not None
    assert i_retry is not None
    assert (
        recovered,
        i_run.job_record.get(RefineRecordKey.JOB),
        i_retry.job_record.get(RefineRecordKey.JOB),
        find_running_units(REPO, ClusterJobs()),
    ) == ((), u_run, u_retry, {n_running, n_retried})


@pytest.mark.parametrize("claim", [CONST_ROADMAP_OWNER_HUMAN, CONST_ROADMAP_OWNER_AGENT])
def test_poll_keeps_person_and_agent_claims(cluster: FakeCluster, claim: str) -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue("fix(ci): claimed", fields={**PLACED, ItemField.STATUS: "New"})
    item = store.item(num)
    assert item is not None
    store.set_field(
        item,
        ItemField.OWNER,
        claim,
        marks={
            RefineRecordKey.JOB: "missing-unit",
            RefineRecordKey.JOB_AT: NOW.isoformat(),
            RefineRecordKey.JOB_DEADLINE: NOW.isoformat(),
        },
    )

    recovered = recover_checkouts(
        store, repo=REPO, jobs=ClusterJobs(), now=NOW + timedelta(hours=1)
    )
    after = store.item(num)
    assert after is not None
    assert (recovered, after.owner, after.job_record.get(RefineRecordKey.JOB)) == (
        (),
        claim,
        "missing-unit",
    )


def test_dry_run_poll_sends_zero_http_requests(
    cli: Callable[..., Any],
    github_api: GitHubApiFake,
    cluster: FakeCluster,
) -> None:
    res = cli(["roadmap", "step", "recover", "-R", REPO, "--dry-run"])
    res_run = cli(["roadmap", "run", "--dry-run", "-R", REPO])
    assert (
        res.exit_code,
        res_run.exit_code,
        github_api.sent,
        cluster.custom_objects.calls,
        cluster.core.calls,
    ) == (0, 0, [], [], [])


def test_current_jobs_check_out_before_work_and_check_in_on_end(
    stage_repo: StageRepo,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Refine (+ refine_judge under refine check-out with no own check-out)
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_visibility(is_private=True)
    store.seed_file(".github/labels.yml", LABELS_YML)
    bot_login = next(iter(bot_logins()))
    n_ref = store.seed_issue(
        "fix(ci): refine checkout",
        author_login=bot_login,
        fields={**PLACED, ItemField.STATUS: "New"},
    )
    model_fake.answer(READY)
    judge_records: list[dict[str, str]] = []

    def _fake_judge(
        verifier: Any,
        item: Any,
        body: str,
        proposal: Any,
        source: Any,
        **kwargs: Any,
    ) -> tuple[JudgeVerdict, tuple[str, ...]]:
        cur = store.item(n_ref, fresh=True)
        assert cur is not None
        judge_records.append(dict(cur.job_record))
        return JudgeVerdict.APPROVED, ()

    monkeypatch.setattr("devops_cli.roadmap.refine.refine_judge.judge", _fake_judge)
    refine_writer = RefineWriter(store, REPO)
    plan_refine(store, repo=REPO, source=stage_repo.clone, limit=5, writer=refine_writer)

    ref_writes = [
        w.key for w in store.job_writes() if w.number == n_ref and w.key != ItemField.OWNER.value
    ]
    ref_item = store.item(n_ref)
    assert ref_item is not None
    assert ref_writes[:3] == [
        RefineRecordKey.JOB.value,
        RefineRecordKey.JOB_AT.value,
        RefineRecordKey.JOB_DEADLINE.value,
    ]
    assert judge_records
    assert judge_records[0].get(RefineRecordKey.JOB)
    assert not any(k.startswith("refine_judge.") for k in judge_records[0])
    assert ref_item.job_record.get(RefineRecordKey.JOB) is None
    assert ref_item.job_record.get(RefineRecordKey.JOB_RESULT) is not None

    # 2. Intake (existing issue placement)
    n_int = store.seed_issue("fix(ci): intake candidate")
    intake_plan = plan_intake(store, repo=REPO, model=FakeIntakeModel(), issues=[n_int])
    apply_intake(store, intake_plan, repo=REPO)
    int_writes = [
        w.key for w in store.job_writes() if w.number == n_int and w.key != ItemField.OWNER.value
    ]
    int_item = store.item(n_int)
    assert int_item is not None
    assert int_writes[:3] == [
        IntakeRecordKey.JOB.value,
        IntakeRecordKey.JOB_AT.value,
        IntakeRecordKey.JOB_DEADLINE.value,
    ]
    assert int_item.job_record.get(IntakeRecordKey.JOB) is None
    assert int_item.job_record.get(IntakeRecordKey.JOB_RESULT) is not None

    # 3. Alternatives (docs skip-class check via AlternativesWriter)
    n_alt = store.seed_issue(
        "docs: update architecture notes", fields={**PLACED, ItemField.STATUS: "New"}
    )
    monkeypatch.setattr(alt_mod, "web_search_of", lambda _s: WebSearch(on=True))
    alt_writer = AlternativesWriter(store, REPO)
    plan_alternatives(
        store, repo=REPO, item_number=n_alt, writer=alt_writer, source=stage_repo.clone
    )
    alt_writes = [
        w.key for w in store.job_writes() if w.number == n_alt and w.key != ItemField.OWNER.value
    ]
    alt_item = store.item(n_alt)
    assert alt_item is not None
    assert alt_writes[:3] == [
        AlternativesRecordKey.JOB.value,
        AlternativesRecordKey.JOB_AT.value,
        AlternativesRecordKey.JOB_DEADLINE.value,
    ]
    assert alt_item.job_record.get(AlternativesRecordKey.JOB) is None
    assert alt_item.job_record.get(AlternativesRecordKey.JOB_RESULT) is not None


def test_poll_covers_stage_and_implement_and_stage_row_leaves_recovery_to_poll(
    stage_repo: StageRepo,
    cluster: FakeCluster,
) -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    n_stage = store.seed_issue("fix(ci): stale stage", fields={**PLACED, ItemField.STATUS: "Ready"})
    n_impl = store.seed_issue(
        "fix(ci): stale impl", fields={**PLACED, ItemField.STATUS: "In Progress"}
    )
    n_impl_pending = store.seed_issue(
        "fix(ci): unreported impl", fields={**PLACED, ItemField.STATUS: "In Progress"}
    )
    stage_item = store.item(n_stage)
    impl_item = store.item(n_impl)
    pending_impl = store.item(n_impl_pending)
    assert stage_item is not None
    assert impl_item is not None
    assert pending_impl is not None
    store.set_field(
        stage_item,
        ItemField.OWNER,
        CONST_ROADMAP_OWNER_SERVICE,
        marks={
            StageRecordKey.JOB: "devops-cli-stage-roadmap-1-stale",
            StageRecordKey.JOB_AT: NOW.isoformat(),
            StageRecordKey.JOB_DEADLINE: (NOW + timedelta(hours=3)).isoformat(),
        },
    )
    store.set_field(
        impl_item,
        ItemField.OWNER,
        CONST_ROADMAP_OWNER_SERVICE,
        marks={
            ImplementRecordKey.JOB: "devops-cli-implement-roadmap-2-stale",
            ImplementRecordKey.JOB_STATE: "failed",
        },
    )
    store.set_field(
        pending_impl,
        ItemField.OWNER,
        CONST_ROADMAP_OWNER_SERVICE,
        marks={
            ImplementRecordKey.JOB: "devops-cli-implement-roadmap-3-unreported",
        },
    )
    cluster.custom_objects.objects[JOBS] = [
        _listed_job(
            "devops-cli-implement-roadmap-2-stale", n_impl, "Failed", reason="BackoffLimitExceeded"
        ),
        _listed_job(
            "devops-cli-implement-roadmap-3-unreported",
            n_impl_pending,
            "Failed",
            reason="BackoffLimitExceeded",
        ),
    ]

    stage_res = run_stage_round(
        store, repo=REPO, source=stage_repo.clone, now=NOW + timedelta(minutes=1)
    )
    after_stage_row = store.item(n_stage)
    assert after_stage_row is not None
    assert (stage_res.recovered, after_stage_row.job_record.get(StageRecordKey.JOB)) == (
        (),
        "devops-cli-stage-roadmap-1-stale",
    )

    recovered = recover_checkouts(
        store, repo=REPO, jobs=ClusterJobs(), now=NOW + timedelta(minutes=2)
    )
    after_stage = store.item(n_stage)
    after_impl = store.item(n_impl)
    after_pending = store.item(n_impl_pending)
    assert after_stage is not None
    assert after_impl is not None
    assert after_pending is not None
    assert (
        {(r.number, r.job, r.result) for r in recovered},
        after_stage.job_record.get(StageRecordKey.JOB),
        after_stage.owner,
        after_impl.job_record.get(ImplementRecordKey.JOB),
        job_holds(after_impl),
        after_impl.owner,
        after_pending.job_record.get(ImplementRecordKey.JOB),
        job_holds(after_pending),
        after_pending.owner,
    ) == (
        {(n_stage, CheckoutJob.STAGE, "gone"), (n_impl, CheckoutJob.IMPLEMENT, "failed")},
        None,
        None,
        None,
        False,
        None,
        "devops-cli-implement-roadmap-3-unreported",
        True,
        CONST_ROADMAP_OWNER_SERVICE,
    )


def test_recover_step_cli_confirm_errors_and_run_adapter(
    cli: Callable[..., Any],
    cluster: FakeCluster,
) -> None:
    from devops_cli.exceptions import DevOpsCLIError
    from devops_cli.roadmap.run import _run_recover_adapter
    from devops_cli.roadmap.stores.store import install_roadmap_store, reset_roadmap_store

    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue("fix(ci): cli recover", fields={**PLACED, ItemField.STATUS: "New"})
    check_out(store, num, CheckoutJob.REFINE, repo=REPO, unit="u-gone", deadline=NOW, now=NOW)

    install_roadmap_store(lambda _r, **_kw: store)
    try:
        confirm_res = cli(["roadmap", "step", "recover", "-R", REPO, "--confirm"])
    finally:
        reset_roadmap_store()

    assert confirm_res.exit_code == 0, confirm_res.output
    recovered_json = json.loads(confirm_res.output.strip().splitlines()[-1])
    assert recovered_json["recovered"][0]["result"] == "gone"

    bad_repo = cli(["roadmap", "step", "recover", "-R", "invalid-repo", "--confirm"])

    def _fail_store(*_args: Any, **_kwargs: Any) -> Any:
        raise DevOpsCLIError("store unavailable")

    install_roadmap_store(_fail_store)
    try:
        err_res = cli(["roadmap", "step", "recover", "-R", REPO, "--confirm"])
    finally:
        reset_roadmap_store()

    check_out(store, num, CheckoutJob.INTAKE, repo=REPO, unit="u-gone-2", deadline=NOW, now=NOW)
    _run_recover_adapter(store, repo=REPO, now=NOW + timedelta(minutes=1))
    after = store.item(num)
    assert after is not None
    assert after.job_record.get(IntakeRecordKey.JOB) is None
    assert (bad_repo.exit_code, err_res.exit_code) == (1, 1)


def test_checkout_edge_cases_and_pod_only_recovery(cluster: FakeCluster) -> None:
    from devops_cli.roadmap.checkout import end_write_check_in

    store = InMemoryRoadmapStore(repo=REPO)
    n_claimed = store.seed_issue(
        "fix(ci): human", fields={**PLACED, ItemField.OWNER: CONST_ROADMAP_OWNER_HUMAN}
    )
    n_running_pod = store.seed_issue("fix(ci): pod run", fields={**PLACED, ItemField.STATUS: "New"})
    n_failed_pod = store.seed_issue("fix(ci): pod fail", fields={**PLACED, ItemField.STATUS: "New"})
    n_oom_pod = store.seed_issue("fix(ci): pod oom", fields={**PLACED, ItemField.STATUS: "New"})
    n_mismatch = store.seed_issue(
        "fix(ci): wrong label", fields={**PLACED, ItemField.STATUS: "New"}
    )

    assert check_out(store, n_claimed, CheckoutJob.REFINE, repo=REPO) is None
    assert (
        end_write_check_in(store, n_running_pod, CheckoutJob.REFINE, unit=None, result="ok") == {}
    )

    u_run = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{n_running_pod}-prun"
    u_fail = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{n_failed_pod}-pfai"
    u_oom = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{n_oom_pod}-poom"
    u_mis = f"devops-cli-refine-{RepoRef(REPO).repo_label}-{n_mismatch}-pmis"

    target_run = store.item(n_running_pod)
    assert target_run is not None
    store.set_marks(
        target_run,
        {
            RefineRecordKey.JOB: u_run,
            RefineRecordKey.JOB_AT: NOW.isoformat(),
            RefineRecordKey.JOB_DEADLINE: "not-an-iso-time",
        },
    )
    check_out(
        store,
        n_failed_pod,
        CheckoutJob.REFINE,
        repo=REPO,
        unit=u_fail,
        deadline=NOW + timedelta(hours=1),
        now=NOW,
    )
    check_out(
        store,
        n_oom_pod,
        CheckoutJob.REFINE,
        repo=REPO,
        unit=u_oom,
        deadline=NOW + timedelta(hours=1),
        now=NOW,
    )
    check_out(
        store,
        n_mismatch,
        CheckoutJob.REFINE,
        repo=REPO,
        unit=u_mis,
        deadline=NOW + timedelta(hours=1),
        now=NOW,
    )
    assert check_out(store, n_oom_pod, CheckoutJob.REFINE, repo=REPO) is None

    cluster.custom_objects.objects[JOBS] = [_listed_job(u_mis, n_mismatch + 999)]
    p_run = pod(f"{u_run}-p1", "devops", phase="Running")
    p_run.metadata.labels = {JOB_POD_SELECTOR_LABEL: u_run}
    p_fail = pod(f"{u_fail}-p1", "devops", phase="Failed")
    p_fail.metadata.labels = {JOB_POD_SELECTOR_LABEL: u_fail}
    p_oom = pod(
        f"{u_oom}-p1",
        "devops",
        phase="Failed",
        statuses=[status("agent", terminated(137, CONST_K8S_REASON_OOM_KILLED))],
    )
    p_oom.metadata.labels = {JOB_POD_SELECTOR_LABEL: u_oom}
    cluster.core.answers["list_namespaced_pod"] = [p_run, p_fail, p_oom]

    assert recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW, dry_run=True) == ()
    recovered = recover_checkouts(
        store, repo=REPO, jobs=ClusterJobs(), now=NOW + timedelta(minutes=1)
    )
    assert {(r.number, r.result) for r in recovered} == {
        (n_failed_pod, "failed"),
        (n_oom_pod, "oom"),
    }
    still_running = store.item(n_running_pod)
    assert still_running is not None
    assert still_running.job_record.get(RefineRecordKey.JOB) == u_run
