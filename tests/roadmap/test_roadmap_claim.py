"""The claim of a roadmap Item (#2910): the `owner/*` label family, the rule of a claim, the
commands `devops roadmap claim` and `devops roadmap release`, and the Status In Progress that the
claim of an agent sets (#4685).

The rule and the family run against both adapters of the store: the in-memory one, and the
GitHub one over `GitHubFake`, the `gh` process edge.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol

import pytest

from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.roadmap import RoadmapClaimError, RoadmapItemChangedError
from devops_cli.roadmap.claim import (
    Claimant,
    apply_claim,
    claimed_by,
    plan_claim,
    render_claim_plan,
)
from devops_cli.roadmap.pull_status import set_claimed_status
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import (
    ClaimRecordKey,
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    Item,
    ItemField,
    RoadmapStore,
    StageRecordKey,
)
from tests.support.fakes.github import RunnerSession
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
ITEM = ("priority/p2-medium",)


class World(Protocol):
    """One repository, the job's store on it, and what a person does on GitHub."""

    store: RoadmapStore

    def seed(self, *labels: str) -> int: ...

    def seed_pull(self, number: int, slug: str = "work") -> int: ...

    def seed_branch(self, number: int, slug: str = "work") -> str: ...

    def seed_closed(self, *labels: str) -> int: ...

    def person_adds(self, number: int, label: str) -> None: ...

    def labels(self, number: int) -> list[str]: ...

    def writes(self) -> int: ...


class MemoryWorld:
    def __init__(self) -> None:
        self._roadmap = InMemoryRoadmapStore(repo=REPO)
        self.store: RoadmapStore = self._roadmap

    def seed(self, *labels: str) -> int:
        return self._roadmap.seed_issue("work", labels=labels)

    def seed_pull(self, number: int, slug: str = "work") -> int:
        return self._roadmap.seed_pull("pr", head_ref=f"feat/{number}-{slug}")

    def seed_branch(self, number: int, slug: str = "work") -> str:
        name = f"feat/{number}-{slug}"
        self._roadmap.seed_branch(name)
        return name

    def seed_closed(self, *labels: str) -> int:
        return self._roadmap.seed_issue("done", state=GitHubState.CLOSED, labels=labels)

    def person_adds(self, number: int, label: str) -> None:
        self._roadmap.as_actor("alice").add_label(number, label)

    def labels(self, number: int) -> list[str]:
        return next(list(i.labels) for i in self._roadmap.issues() if i.number == number)

    def writes(self) -> int:
        return len(self._roadmap.job_writes())


class GitHubWorld:
    def __init__(self) -> None:
        self.github = GitHubFake(REPO)
        self.store: RoadmapStore = GitHubRoadmapStore(
            REPO, runner=self.github, session=RunnerSession(self.github)
        )

    def seed(self, *labels: str) -> int:
        number = len(self.github.issues) + 1
        self.github.seed_issue(number, "work", labels=labels)
        return number

    def seed_pull(self, number: int, slug: str = "work") -> int:
        pr_number = len(self.github.issues) + 1
        self.github.seed_pull(pr_number, "pr", head_ref=f"feat/{number}-{slug}")
        return pr_number

    def seed_branch(self, number: int, slug: str = "work") -> str:
        name = f"feat/{number}-{slug}"
        self.github.branches.add(name)
        return name

    def seed_closed(self, *labels: str) -> int:
        number = len(self.github.issues) + 1
        self.github.seed_issue(number, "done", state="closed", labels=labels)
        return number

    def person_adds(self, number: int, label: str) -> None:
        self.github.issues[number]["labels"].append({"name": label})

    def labels(self, number: int) -> list[str]:
        return self.github.labels(number)

    def writes(self) -> int:
        return len(self.github.writes())


@pytest.fixture(params=["memory", "github"])
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    yield MemoryWorld() if request.param == "memory" else GitHubWorld()


def read(world: World, number: int) -> Item:
    found = world.store.item(number)
    assert found is not None
    return found


def claim(world: World, number: int, claimant: Claimant | None) -> bool:
    """Plan and apply a claim of `number`, or a release when `claimant` is None."""
    return apply_claim(world.store, plan_claim(world.store, number, claimant, REPO))


def owner_labels(world: World, number: int) -> list[str]:
    return [label for label in world.labels(number) if label.startswith("owner/")]


# ── The owner label family ────────────────────────────────────────────────────


def test_the_owner_is_read_from_its_label_family(world: World) -> None:
    held = world.seed(*ITEM, "owner/agent")
    free = world.seed(*ITEM)
    assert (read(world, held).owner, read(world, free).owner) == ("Agent", None)


def test_a_label_a_person_adds_beside_the_services_is_the_owner(world: World) -> None:
    number = world.seed(*ITEM)
    world.store.set_field(read(world, number), ItemField.OWNER, "Service")
    world.person_adds(number, "owner/human")
    assert (read(world, number).owner, owner_labels(world, number)) == (
        "Human",
        ["owner/service", "owner/human"],
    )


def test_a_job_write_of_the_owner_raises_after_a_persons_change(world: World) -> None:
    number = world.seed(*ITEM)
    seen = read(world, number)
    world.person_adds(number, "owner/human")
    with pytest.raises(RoadmapItemChangedError, match="Owner is Human"):
        world.store.set_field(seen, ItemField.OWNER, "Service")
    assert owner_labels(world, number) == ["owner/human"]


# ── The rule of a claim ───────────────────────────────────────────────────────


def test_a_claim_of_a_free_item_sets_one_owner_label(world: World) -> None:
    number = world.seed(*ITEM, "type/bug")
    assert claim(world, number, Claimant.AGENT) is True
    assert (world.labels(number), read(world, number).owner) == (
        ["priority/p2-medium", "type/bug", "owner/agent"],
        "Agent",
    )


def test_a_person_takes_an_item_from_the_service(world: World) -> None:
    number = world.seed(*ITEM, "owner/service")
    assert claim(world, number, Claimant.HUMAN) is True
    assert owner_labels(world, number) == ["owner/human"]


@pytest.mark.parametrize(
    ("held", "claimant"),
    [
        ("owner/human", Claimant.AGENT),
        ("owner/agent", Claimant.HUMAN),
    ],
)
def test_a_second_owner_is_refused_with_the_owner_named(
    world: World, held: str, claimant: Claimant
) -> None:
    number = world.seed(*ITEM, held)
    before = world.writes()
    with pytest.raises(RoadmapClaimError, match=held.removeprefix("owner/")):
        plan_claim(world.store, number, claimant, REPO)
    assert (owner_labels(world, number), world.writes()) == ([held], before)


def test_a_claim_by_the_owner_that_holds_the_item_sends_no_write(world: World) -> None:
    number = world.seed(*ITEM, "owner/agent")
    before = world.writes()
    assert claim(world, number, Claimant.AGENT) is False
    assert world.writes() == before


def test_a_claim_made_after_the_plan_is_refused_and_never_reverted(world: World) -> None:
    number = world.seed(*ITEM)
    plan = plan_claim(world.store, number, Claimant.AGENT, REPO)
    world.person_adds(number, "owner/human")
    with pytest.raises(RoadmapClaimError, match="human"):
        apply_claim(world.store, plan)
    assert owner_labels(world, number) == ["owner/human"]


def test_an_issue_with_no_priority_is_no_item_to_claim(world: World) -> None:
    number = world.seed("type/bug")
    with pytest.raises(DevOpsCLIError, match=f"#{number} is not an item of the roadmap"):
        plan_claim(world.store, number, Claimant.AGENT, REPO)


def test_a_closed_issue_cannot_be_claimed_but_its_stray_owner_can_be_released() -> None:
    roadmap = InMemoryRoadmapStore(repo=REPO)
    closed = roadmap.seed_issue("done", state=GitHubState.CLOSED, labels=ITEM)
    stray = roadmap.seed_issue("done", state=GitHubState.CLOSED, labels=(*ITEM, "owner/human"))

    with pytest.raises(RoadmapClaimError, match=f"#{closed} is closed"):
        plan_claim(roadmap, closed, Claimant.HUMAN, REPO)
    assert apply_claim(roadmap, plan_claim(roadmap, stray, None, REPO)) is True


def test_a_release_clears_the_owner_and_keeps_the_other_labels(world: World) -> None:
    number = world.seed(*ITEM, "owner/agent", "type/bug")
    assert claim(world, number, None) is True
    assert world.labels(number) == ["priority/p2-medium", "type/bug"]


def test_a_release_of_a_free_item_sends_no_write(world: World) -> None:
    number = world.seed(*ITEM)
    before = world.writes()
    assert claim(world, number, None) is False
    assert world.writes() == before


@pytest.mark.parametrize(
    ("label", "held_by"),
    [("owner/service", None), ("owner/agent", "agent"), ("owner/human", "human"), ("", None)],
)
def test_only_an_agent_and_a_person_hold_an_item_against_the_jobs(
    world: World, label: str, held_by: str | None
) -> None:
    assert claimed_by(read(world, world.seed(*ITEM, *filter(None, [label])))) == held_by


def test_the_plan_names_the_item_and_the_change() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("Fix it", labels=("priority/p2-medium", "owner/service"))
    plan = plan_claim(store, number, Claimant.HUMAN, REPO)
    assert render_claim_plan(plan) == f"Item #{number}: Fix it\nOwner: Service -> Human"


# ── The Status of an agent's claim (#4685) ────────────────────────────────────


def status_labels(world: World, number: int) -> list[str]:
    return [label for label in world.labels(number) if label.startswith("status/")]


def stage_plan(world: World, number: int) -> int:
    """Open the plan draft of `number` on a branch that names the Item, and record it."""
    pull = world.seed_pull(number)
    world.store.set_marks(
        read(world, number),
        {StageRecordKey.BRANCH: f"feat/{number}-work", StageRecordKey.PR: str(pull)},
    )
    return pull


def implement_on_plan_branch(world: World, number: int) -> None:
    """Record that an implement run of the staged Item `number` works on the branch of its plan."""
    pull = stage_plan(world, number)
    world.store.set_marks(
        read(world, number),
        {ImplementRecordKey.BRANCH: f"feat/{number}-work", ImplementRecordKey.PR: str(pull)},
    )


@pytest.mark.parametrize("status", ["", "status/new", "status/ready", "status/planned"])
def test_an_agents_claim_moves_the_item_forward_to_in_progress(world: World, status: str) -> None:
    number = world.seed(*ITEM, *filter(None, [status]))
    written = set_claimed_status(world.store, number)
    assert (written, status_labels(world, number)) == (True, ["status/in-progress"])


@pytest.mark.parametrize("status", ["status/blocked", "status/in-progress", "status/in-review"])
def test_an_agents_claim_never_moves_the_item_back_or_out_of_blocked(
    world: World, status: str
) -> None:
    number = world.seed(*ITEM, status)
    written = set_claimed_status(world.store, number)
    assert (written, status_labels(world, number), world.writes()) == (False, [status], 0)


def test_an_agents_claim_keeps_a_stop_of_the_implement_job_blocked(world: World) -> None:
    number = world.seed(*ITEM)
    stop = {ImplementRecordKey.STOPPED: "group 2"}
    world.store.set_field(read(world, number), ItemField.STATUS, "Blocked", marks=stop)
    before = world.writes()
    written = set_claimed_status(world.store, number)
    assert (written, status_labels(world, number), world.writes()) == (
        False,
        ["status/blocked"],
        before,
    )


def test_an_agent_claim_records_the_replaced_status(world: World) -> None:
    from devops_cli.roadmap.stores.store import ClaimRecordKey

    planned = world.seed(*ITEM, "status/planned")
    none = world.seed(*ITEM)
    assert set_claimed_status(world.store, planned) is True
    assert set_claimed_status(world.store, none) is True
    assert (
        read(world, planned).job_record.get(ClaimRecordKey.REPLACED_STATUS),
        status_labels(world, planned),
    ) == ("Planned", ["status/in-progress"])
    assert (
        read(world, none).job_record.get(ClaimRecordKey.REPLACED_STATUS),
        status_labels(world, none),
    ) == (None, ["status/in-progress"])


def test_a_release_restores_the_status_of_an_agent_claim(world: World) -> None:
    from devops_cli.roadmap.implement.implement_outside import require_startable

    # Case 1: Planned Item
    planned = world.seed(*ITEM, "status/planned")
    assert claim(world, planned, Claimant.AGENT) is True
    assert set_claimed_status(world.store, planned) is True
    assert (read(world, planned).owner, status_labels(world, planned)) == (
        "Agent",
        ["status/in-progress"],
    )
    assert claim(world, planned, None) is True
    assert (read(world, planned).owner, status_labels(world, planned)) == (
        None,
        ["status/planned"],
    )
    require_startable(world.store, planned)

    # Case 2: Ready Item
    ready = world.seed(*ITEM, "status/ready")
    assert claim(world, ready, Claimant.AGENT) is True
    assert set_claimed_status(world.store, ready) is True
    assert claim(world, ready, None) is True
    assert (read(world, ready).owner, status_labels(world, ready)) == (
        None,
        ["status/ready"],
    )

    # Case 3: Open pull request
    with_pull = world.seed(*ITEM, "status/planned")
    world.seed_pull(with_pull)
    assert claim(world, with_pull, Claimant.AGENT) is True
    assert set_claimed_status(world.store, with_pull) is True
    assert claim(world, with_pull, None) is True
    assert (read(world, with_pull).owner, status_labels(world, with_pull)) == (
        None,
        ["status/in-progress"],
    )

    # Case 4: Running Job
    with_job = world.seed(*ITEM, "status/planned")
    assert claim(world, with_job, Claimant.AGENT) is True
    assert set_claimed_status(world.store, with_job) is True
    world.store.set_marks(read(world, with_job), {ImplementRecordKey.JOB: "runner-1"})
    assert claim(world, with_job, None) is True
    assert (read(world, with_job).owner, status_labels(world, with_job)) == (
        None,
        ["status/in-progress"],
    )

    # Case 5: Blocked Item
    blocked = world.seed(*ITEM)
    world.store.set_field(
        read(world, blocked),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 1"},
    )
    assert claim(world, blocked, Claimant.AGENT) is True
    assert claim(world, blocked, None) is True
    assert (read(world, blocked).owner, status_labels(world, blocked)) == (
        None,
        ["status/blocked"],
    )

    # Case 6: Status that a person set
    person = world.seed(*ITEM)
    world.person_adds(person, "status/in-progress")
    assert claim(world, person, Claimant.AGENT) is True
    assert claim(world, person, None) is True
    assert (read(world, person).owner, status_labels(world, person)) == (
        None,
        ["status/in-progress"],
    )

    # Case 7: Closed issue
    closed = world.seed_closed(*ITEM, "owner/agent", "status/planned")
    before_writes = world.writes()
    assert claim(world, closed, None) is True
    assert (read(world, closed).owner, status_labels(world, closed)) == (
        None,
        ["status/planned"],
    )
    assert world.writes() == before_writes + 1


def test_a_release_restores_the_status_of_a_staged_item(world: World) -> None:
    """A staged Item waits for its implement Job with its plan draft open, so the release counts
    that draft as no work on the Item (#11547)."""
    from devops_cli.roadmap.implement.implement_outside import require_startable

    # Case 1: staged Ready Item with its plan draft open
    ready = world.seed(*ITEM, "status/ready")
    stage_plan(world, ready)
    assert claim(world, ready, Claimant.AGENT) is True
    assert set_claimed_status(world.store, ready) is True
    assert (read(world, ready).owner, status_labels(world, ready)) == (
        "Agent",
        ["status/in-progress"],
    )
    assert claim(world, ready, None) is True
    assert (read(world, ready).owner, status_labels(world, ready)) == (
        None,
        ["status/ready"],
    )
    require_startable(world.store, ready)

    # Case 2: staged Planned Item with its plan draft open
    planned = world.seed(*ITEM, "status/planned")
    stage_plan(world, planned)
    assert claim(world, planned, Claimant.AGENT) is True
    assert set_claimed_status(world.store, planned) is True
    assert claim(world, planned, None) is True
    assert (read(world, planned).owner, status_labels(world, planned)) == (
        None,
        ["status/planned"],
    )

    # Case 3: staged Item with another open pull request
    other = world.seed(*ITEM, "status/ready")
    stage_plan(world, other)
    world.seed_pull(other, slug="delivery")
    assert claim(world, other, Claimant.AGENT) is True
    assert set_claimed_status(world.store, other) is True
    assert claim(world, other, None) is True
    assert (read(world, other).owner, status_labels(world, other)) == (
        None,
        ["status/in-progress"],
    )

    # Case 4: an implement Job stopped on the plan branch, and `implement: retry` gave the Item back
    retried = world.seed(*ITEM, "status/ready")
    implement_on_plan_branch(world, retried)
    assert claim(world, retried, Claimant.AGENT) is True
    assert set_claimed_status(world.store, retried) is True
    assert claim(world, retried, None) is True
    assert (read(world, retried).owner, status_labels(world, retried)) == (
        None,
        ["status/ready"],
    )


def test_a_release_keeps_in_progress_for_a_delivery_on_the_plan_branch(world: World) -> None:
    """The Item was In Progress before the claim, because an implement run works on the branch of
    its plan. So its plan draft is the delivery and still works on the Item after the release."""
    number = world.seed(*ITEM, "status/ready")
    implement_on_plan_branch(world, number)
    write_status(world.store, read(world, number), StatusFacts(pull_open=True))
    assert claim(world, number, Claimant.AGENT) is True
    assert claim(world, number, None) is True
    assert (read(world, number).owner, status_labels(world, number)) == (
        None,
        ["status/in-progress"],
    )


def test_a_release_gives_an_item_back_whose_run_on_the_plan_branch_yielded(world: World) -> None:
    """An agent claims an Item while an implement run works on the branch of its plan. The run
    yields to the claim and delivers nothing, so the released Item waits for its next Job."""
    number = world.seed(*ITEM, "status/ready")
    implement_on_plan_branch(world, number)
    write_status(world.store, read(world, number), StatusFacts(pull_open=True))
    assert claim(world, number, Claimant.AGENT) is True
    world.store.set_marks(
        read(world, number), {ImplementRecordKey.RESULT: ImplementResult.YIELDED.value}
    )
    assert claim(world, number, None) is True
    assert (read(world, number).owner, status_labels(world, number)) == (
        None,
        ["status/ready"],
    )


def test_a_release_ignores_the_status_that_an_earlier_claim_replaced(world: World) -> None:
    """The first claim replaced Ready. An implement run on the plan branch then set In Progress, so
    the second claim replaced no Status, and its release keeps In Progress."""
    number = world.seed(*ITEM, "status/ready")
    assert claim(world, number, Claimant.AGENT) is True
    assert set_claimed_status(world.store, number) is True
    assert claim(world, number, None) is True
    implement_on_plan_branch(world, number)
    write_status(world.store, read(world, number), StatusFacts(pull_open=True))
    assert claim(world, number, Claimant.AGENT) is True
    assert set_claimed_status(world.store, number) is False
    assert read(world, number).job_record.get(ClaimRecordKey.REPLACED_STATUS) is None
    assert claim(world, number, None) is True
    assert status_labels(world, number) == ["status/in-progress"]


def test_an_agent_takes_a_free_service_item(world: World) -> None:
    number = world.seed(*ITEM, "owner/service")
    assert claim(world, number, Claimant.AGENT) is True
    assert (read(world, number).owner, owner_labels(world, number)) == (
        "Agent",
        ["owner/agent"],
    )


def test_an_agent_claim_stops_on_service_branch_or_open_pull(world: World) -> None:
    branched = world.seed(*ITEM, "owner/service")
    world.seed_branch(branched, "slug")
    before = world.writes()
    with pytest.raises(RoadmapClaimError, match="branch"):
        plan_claim(world.store, branched, Claimant.AGENT, REPO)
    assert (owner_labels(world, branched), world.writes()) == (["owner/service"], before)

    pulled = world.seed(*ITEM, "owner/service")
    world.seed_pull(pulled, "slug")
    before_pull = world.writes()
    with pytest.raises(RoadmapClaimError, match="pull request"):
        plan_claim(world.store, pulled, Claimant.AGENT, REPO)
    assert (owner_labels(world, pulled), world.writes()) == (["owner/service"], before_pull)


@pytest.mark.parametrize(
    "marks",
    [
        {ImplementRecordKey.PUBLISHED_SHA: "deadbeef"},
        {ImplementRecordKey.RESULT: "drafted"},
    ],
)
def test_an_agent_claim_stops_on_a_passed_publish_job(
    world: World, marks: dict[ImplementRecordKey, str]
) -> None:
    number = world.seed(*ITEM, "owner/service")
    world.store.set_marks(read(world, number), marks)
    before = world.writes()
    with pytest.raises(RoadmapClaimError, match="publish"):
        plan_claim(world.store, number, Claimant.AGENT, REPO)
    assert (owner_labels(world, number), world.writes()) == (["owner/service"], before)


def test_claim_held_refusal_names_agent_and_person(world: World) -> None:
    number = world.seed(*ITEM, "owner/human")
    with pytest.raises(RoadmapClaimError) as exc_info:
        plan_claim(world.store, number, Claimant.AGENT, REPO)
    text = str(exc_info.value)
    assert "Only a person can take an item from the Service" not in text
    assert "agent" in text.lower()
    assert "person" in text.lower()


def test_a_release_restores_new_when_claim_replaced_new(world: World) -> None:
    new_item = world.seed(*ITEM, "status/new")
    assert claim(world, new_item, Claimant.AGENT) is True
    assert set_claimed_status(world.store, new_item) is True
    assert (read(world, new_item).owner, status_labels(world, new_item)) == (
        "Agent",
        ["status/in-progress"],
    )
    assert claim(world, new_item, None) is True
    assert (read(world, new_item).owner, status_labels(world, new_item)) == (
        None,
        ["status/new"],
    )

    with_pull = world.seed(*ITEM, "status/new")
    world.seed_pull(with_pull, "open-work")
    assert claim(world, with_pull, Claimant.AGENT) is True
    assert set_claimed_status(world.store, with_pull) is True
    assert claim(world, with_pull, None) is True
    assert status_labels(world, with_pull) == ["status/in-progress"]

    with_job = world.seed(*ITEM, "status/new")
    assert claim(world, with_job, Claimant.AGENT) is True
    assert set_claimed_status(world.store, with_job) is True
    world.store.set_marks(read(world, with_job), {ImplementRecordKey.JOB: "runner-1"})
    assert claim(world, with_job, None) is True
    assert status_labels(world, with_job) == ["status/in-progress"]
