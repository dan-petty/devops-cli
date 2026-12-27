"""What the tests of the brain review share (#11723, #11742, #11863): the settings of a run, the
entries and the proposals of jobs in the in-memory Valkey, the files of a repository, the model that
answers a case, and the run itself.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import pytest
from fakeredis import FakeValkey

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import stage_job_name
from devops_cli.roadmap import brain_store
from devops_cli.roadmap.brain_audit import BrainRunResult
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_review import run_review
from devops_cli.roadmap.brain_store import Caller, ProposalRequest, ProposeResult, rev_of
from devops_cli.roadmap.brain_upkeep import EntryPair
from devops_cli.roadmap.resolve_answer import SpendCap
from devops_cli.roadmap.stores.visibility import visibility_of
from tests.support.fakes.github import GitHubApiFake, github_json, route_file
from tests.support.paths import TESTS_ROOT

REPO, HIDDEN, UNSEEN = "acme/widgets", "acme/hidden", "acme/unseen"
NOW = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
NOW_TEXT = "2026-12-26T21:00:00+00:00"
BEFORE = "2026-12-01T06:00:00+00:00"
LATER = "2026-12-02T06:00:00+00:00"
PRIVATE_RULES = TESTS_ROOT / "roadmap" / "fixtures" / "private-rules.toml"
PENDING = f"roadmap:v1:brain-pending-ws:{REPO}"
CURATOR_PENDING = f"roadmap:v1:brain-pending-curator:{REPO}"
REVS = "roadmap:v1:brain-rev"
HOSTED_MODEL = "openrouter/deepseek/deepseek-v4.1-flash-1214"
CREDENTIAL = "hush-hush-hush"
A, B, C = "a" * 16, "b" * 16, "c" * 16
HEAD = "c0ffee" + "0" * 34
PLAN = "src/widgets/plan.py"
TEXT = "BUDGET = 40_000  # the token budget of a stage plan\n"

type Answer = Callable[[str], str]


@pytest.fixture
def brain_review_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The store serves three repositories: a public one, a private one, and one whose visibility
    GitHub does not give. The private rule file is there, so an entry can become public. The models
    are behind the gateway, as in the pod, so the hosted one has its price."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, HIDDEN, UNSEEN]))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(PRIVATE_RULES))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_URL_HOSTS", json.dumps([]))
    monkeypatch.setenv("DEVOPS_CLI_AI_PROVIDER", "gateway")
    monkeypatch.setenv("DEVOPS_CLI_AI_GATEWAY_URL", "https://gateway.example.com")

    def _no_answer() -> bool:
        raise GitHubOperationError("No answer.", operation="roadmap.read")

    visibility_of(REPO, lambda: False)
    visibility_of(HIDDEN, lambda: True)
    visibility_of(UNSEEN, _no_answer)


def body_of(name: str) -> str:
    return f"The stage plan {name[0]} keeps its token budget below 40k."


def key_of(scope: str) -> str:
    return brain_store.entries_key(scope)


def seed(reader: FakeValkey, name: str = A, **changes: Any) -> dict[str, Any]:
    """Write the entry `name`, active and waiting for its review, with `changes` set. The value None
    removes a field."""
    body = changes.get("body", body_of(name))
    record = {
        "schema": 1,
        "identifier": name,
        "rev": rev_of(body),
        "kind": "insight",
        "title": f"Token budget {name[0]}",
        "body": body,
        "scope": REPO,
        "visibility": "private",
        "gate_private": False,
        "review_state": "pending_review",
        "links": [{"ref": f"gh:{REPO}#7", "checked": False}],
        "origin_class": "workstation",
        "provenance": {"client": "ws-1", "harness": "devops-cli"},
        "marks": [],
        "state": "active",
        "created_at": BEFORE,
        "updated_at": BEFORE,
        "valid_from": BEFORE,
    } | changes
    record = {field: value for field, value in record.items() if value is not None}
    reader.hset(key_of(record["scope"]), name, json.dumps(record, sort_keys=True))
    return record


def approved(reader: FakeValkey, name: str, **changes: Any) -> dict[str, Any]:
    """Write an entry that a review approved, so it can be part of a pair in mode `on`."""
    return seed(reader, name, **({"review_state": "approved"} | changes))


def stored(reader: FakeValkey, name: str = A, scope: str = REPO) -> dict[str, Any]:
    record: dict[str, Any] = json.loads(reader.hget(key_of(scope), name) or "{}")
    return record


def serve(
    api: GitHubApiFake,
    files: Mapping[str, str],
    *,
    repo: str = REPO,
    head: str = HEAD,
    modes: Mapping[str, str] | None = None,
    truncated: bool = False,
) -> None:
    """Serve `files` as the tree of the commit `head` of `repo`. `modes` gives other entries of the
    tree, such as a link, by path."""
    path = f"/repos/{repo}"
    api.route("GET", f"{path}/commits?per_page=1", github_json([{"sha": head}]))
    kinds = dict.fromkeys(files, "100644") | dict(modes or {})
    tree = [{"path": name, "mode": mode, "sha": "1" * 40} for name, mode in kinds.items()]
    api.route(
        "GET",
        f"{path}/git/trees/{head}?recursive=1",
        github_json({"sha": head, "tree": tree, "truncated": truncated}),
    )
    for name in kinds:
        route_file(api, repo, name, head, files.get(name, "the text behind a link"))


def run_name(item: int, attempt: int = 1, *, repo: str = REPO, text: str = "") -> str:
    """The name of a stage run of `item`, as its publish step gives it. A changed `text` of the item
    gives another Workflow."""
    return f"{stage_job_name(RepoRef(repo), item, text)}-{attempt}"


def job_proposes(run: str, request: ProposalRequest) -> ProposeResult:
    """Send `request` as the publish step of `run` does."""
    caller = Caller(GateOrigin.JOB, "kilo", scope=request.scope, run=run)
    result = brain_store.propose(caller, request, now=NOW)
    assert result.ok, result.answer
    return result


def flag(run: str, name: str = A, scope: str = REPO) -> None:
    """Flag the entry `name` as wrong from `run` in `scope`."""
    request = ProposalRequest("wrong", "", scope, identifier=name, topic="check:wrong")
    job_proposes(run, request)


def job_records(reader: FakeValkey, scope: str = REPO) -> list[dict[str, Any]]:
    """The proposals of jobs that wait in `scope`."""
    key = brain_store.pending_key(GateOrigin.JOB, scope)
    return [json.loads(raw) for raw in reader.hvals(key)]


def store_hashes(reader: FakeValkey) -> dict[str, dict[str, str]]:
    """Each hash of the brain but the run records."""
    keys = [key for key in reader.scan_iter("roadmap:v1:brain-*") if "brain-run" not in key]
    return {key: reader.hgetall(key) for key in keys if reader.type(key) == "hash"}


def says(verdict: str = "publish", *findings: Mapping[str, str]) -> Answer:
    """A model that gives `verdict` on the case of the request."""
    return lambda prompt: json.dumps(
        {"case": json.loads(prompt)["case"], "verdict": verdict, "findings": list(findings)}
    )


def relates(relation: str, quote_a: str = "stage plan", quote_b: str = "stage plan") -> Answer:
    """A model that gives the `relation` of the pair of the request."""
    return lambda prompt: json.dumps(
        {
            "case": json.loads(prompt)["case"],
            "relation": relation,
            "quote_a": quote_a,
            "quote_b": quote_b,
        }
    )


def review(
    mode: str = "on",
    *,
    scopes: Sequence[str] = (REPO,),
    pairs: Sequence[tuple[str, str]] = (),
    cap: SpendCap | None = None,
    now: datetime = NOW,
    **options: Any,
) -> BrainRunResult:
    """Run the review over `scopes`, with `pairs` of the repository `REPO`."""
    found = {REPO: [EntryPair(a, b, 0.9) for a, b in pairs]}
    held = cap or SpendCap(0.10)
    return run_review(scopes, found, mode=mode, cap=held, now=now, **options)  # type: ignore[arg-type]
