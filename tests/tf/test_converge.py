"""Tests of `devops tf converge`: the checks before it writes, the move of the rules, the counts of
the plan and the order of the steps (#8160, ADR 0041)."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from typer.testing import CliRunner

from devops_cli.commands.tf import app
from devops_cli.config.constants import CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES
from devops_cli.config.defaults import DEFAULT_TF_INTERRUPT_GRACE_SECONDS
from devops_cli.core.repo import user_data_root
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubApiAccessRefusedError,
    TFAccessRefusedError,
    TFConvergeError,
)
from devops_cli.github.api_guard import require_gh_api_access
from devops_cli.github.session import get_github_session
from devops_cli.tf.access import require_agent_access
from devops_cli.tf.converge import (
    ConvergeContext,
    PlanCounts,
    backup_folder,
    converge,
    kube_env,
    parse_plan_counts,
    plan_converge,
    planned_change_labels,
    planned_ruleset_updates,
    refused_resources,
    require_allowed_counts,
    snapshot_rulesets,
)
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

ROOT = "tf/github/dan-petty"
REPOS = ("devops-cli", "devtools", "danielpetty.com")
EMPTY_RULE_ADDRESS = 'module.repository["danielpetty.com"].github_repository_ruleset.main'
CODE_QUALITY = {"type": "code_quality", "parameters": {"severity": "errors"}}
CODE_COVERAGE = {"type": "code_coverage", "parameters": {"minimum_coverage": 80}}
OTHER_RULE = {"type": "non_fast_forward"}

runner = CliRunner()


def _ruleset_fields(checks: list[dict[str, Any]] | None) -> dict[str, Any]:
    """The planned fields of the ruleset `main` of danielpetty.com, with the given entries of
    `required_status_checks` in its one rules block."""
    return {
        "name": "main",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [],
        "conditions": [{"ref_name": [{"include": ["~DEFAULT_BRANCH"], "exclude": []}]}],
        "etag": "old",
        "rules": [
            {
                "non_fast_forward": True,
                "pull_request": [{"required_approving_review_count": 0}],
                "required_status_checks": checks if checks is not None else [],
            }
        ],
    }


EMPTY_CHECK = {"required_check": [], "strict_required_status_checks_policy": False}
REAL_CHECK = {
    "required_check": [{"context": "ci"}],
    "strict_required_status_checks_policy": False,
}


def _removal(**after: Any) -> dict[str, Any]:
    """A change of the ruleset that removes the empty check, with `after` fields set on top."""
    return {
        "before": _ruleset_fields([EMPTY_CHECK]),
        "after": {**_ruleset_fields([]), **after},
        "after_unknown": {"etag": True},
    }


def _plan_json(*changes: Any) -> str:
    """The `tofu show -json` text of a plan that holds `(address, actions, importing)` changes. A
    fourth item adds the fields `before`, `after` and `after_unknown` to the change."""
    return json.dumps(
        {
            "format_version": "1.2",
            "planned_values": {},
            "resource_changes": [
                {
                    "address": address,
                    **({"type": more[0]["type"]} if more and "type" in more[0] else {}),
                    "change": {
                        "actions": actions,
                        "importing": importing,
                        **({k: v for k, v in more[0].items() if k != "type"} if more else {}),
                    },
                }
                for address, actions, importing, *more in changes
            ],
        }
    )


IMPORT_ONLY = _plan_json(
    ('module.repository["devtools"].github_repository.this', ["no-op"], True),
    ('module.repository["devops-cli"].github_repository_ruleset.main', ["no-op"], True),
)


class RulesetApi:
    """The rulesets of some repositories of GitHub, with the writes that a run makes in order."""

    def __init__(self, api: GitHubApiFake, *, fail_token: bool = False) -> None:
        self.rulesets: dict[str, dict[int, dict[str, Any]]] = {}
        self.writes: list[str] = []
        self.drop_on_put = True
        # The next PUTs that GitHub refuses, one per entry.
        self.refuse_puts = 0
        # Called before each write, to see the state of the disk at that moment.
        self.before_write: Callable[[], None] | None = None
        self._next = 100
        api.serve(self._serve)
        self._fail_token = fail_token

    def add(self, repo: str, name: str, rules: list[dict[str, Any]], **fields: Any) -> int:
        self._next += 1
        self.rulesets.setdefault(repo, {})[self._next] = {
            "id": self._next,
            "name": name,
            "target": "branch",
            "enforcement": "active",
            "bypass_actors": fields.pop("bypass_actors", []),
            "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
            "rules": rules,
            **fields,
        }
        return self._next

    def named(self, repo: str, name: str) -> dict[str, Any] | None:
        return next((r for r in self.rulesets.get(repo, {}).values() if r["name"] == name), None)

    def _serve(self, request: httpx2.Request) -> httpx2.Response | None:
        path = request.url.path
        if path == "/rate_limit":
            if self._fail_token:
                return github_json({"message": "Bad credentials"}, status=401)
            return github_json({"resources": {}})
        found = re.fullmatch(r"/repos/dan-petty/([^/]+)/rulesets(?:/(\d+))?", path)
        if found is None:
            return None
        repo, ident = found.group(1), found.group(2)
        held = self.rulesets.setdefault(repo, {})
        body: dict[str, Any] = json.loads(request.content) if request.content else {}
        if request.method == "GET" and ident is None:
            return github_json([{k: r[k] for k in ("id", "name", "target")} for r in held.values()])
        if request.method == "GET":
            return github_json(held[int(ident)])
        return self._write(request.method, repo, ident, body, held)

    def _write(
        self,
        method: str,
        repo: str,
        ident: str | None,
        body: dict[str, Any],
        held: dict[int, Any],
    ) -> httpx2.Response | None:
        if self.before_write is not None:
            self.before_write()
        self.writes.append(f"{method} {repo} {body.get('name')}")
        if method == "PUT" and self.refuse_puts:
            self.refuse_puts -= 1
            return github_json({"message": "Validation Failed"}, status=422)
        if method == "POST":
            self._next += 1
            held[self._next] = {"id": self._next, **body}
            return github_json(held[self._next], status=201)
        if method == "PUT" and self.drop_on_put:
            held[int(ident or 0)] = {"id": int(ident or 0), **body}
        return github_json(held[int(ident or 0)]) if method == "PUT" else None


@pytest.fixture
def rulesets(github_api: GitHubApiFake) -> RulesetApi:
    """The live rulesets: devops-cli holds both rules in main, devtools holds one, and
    danielpetty.com holds neither."""
    api = RulesetApi(github_api)
    api.add("devops-cli", "main", [OTHER_RULE, copy.deepcopy(CODE_QUALITY), CODE_COVERAGE])
    api.add("devtools", "main", [CODE_QUALITY, OTHER_RULE])
    api.add("danielpetty.com", "main", [OTHER_RULE])
    return api


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A checkout of the repository of the root, with `repositories.yaml` and an initialized root."""
    root = tmp_path / "infra" / ROOT
    root.mkdir(parents=True)
    (root / ".terraform").mkdir()
    (root / "repositories.yaml").write_text(
        "".join(f"{repo}:\n  visibility: public\n" for repo in REPOS)
    )
    return tmp_path / "infra"


class Host:
    """What git, kubectl and tofu answer, and the commands that a run sent them."""

    def __init__(self, fake: ProcessFake, checkout: Path) -> None:
        self.fake = fake
        self.checkout = checkout
        self.plan = IMPORT_ONLY
        self.git = {
            "toplevel": str(checkout),
            "branch": "main",
            "head": "a" * 40,
            "remote": "a" * 40,
            "status": "",
            "origin": "https://github.com/dan-petty/infra.git",
        }
        self.fetch_returncode = 0
        self.kube_ok = True
        self.drift_returncode = 0
        # The saved refresh-only plan of the drift check, once the refresh plan ran.
        self.drift_plan: str | None = None
        # The error of `tofu show -json <plan file>` of the drift check, which then exits 2.
        self.drift_show_error: str | None = None
        self._refreshed = False
        self.tofu_failure: str | None = None
        self.tofu_error: str | None = None
        fake.answer("git", self._git)
        fake.answer("kubectl", self._kubectl)
        fake.answer("tofu", self._tofu)

    def _git(self, call: ProcessCall) -> ProcessAnswer:
        if call.argv[1] == "fetch":
            return ProcessAnswer(
                returncode=self.fetch_returncode,
                stderr="fatal: unable to access the remote" if self.fetch_returncode else "",
            )
        table = {
            ("rev-parse", "--show-toplevel"): "toplevel",
            ("rev-parse", "--abbrev-ref", "HEAD"): "branch",
            ("rev-parse", "HEAD"): "head",
            ("rev-parse", "origin/main"): "remote",
            ("status", "--porcelain", "-z", "--untracked-files=all", "--ignored"): "status",
            ("remote", "get-url", "origin"): "origin",
        }
        key = table.get(call.argv[1:])
        return ProcessAnswer(stdout=self.git[key] if key else "")

    def _kubectl(self, call: ProcessCall) -> ProcessAnswer:
        if "current-context" in call.argv:
            return ProcessAnswer(stdout="homelab\n")
        if self.kube_ok:
            return ProcessAnswer()
        return ProcessAnswer(returncode=1, stderr="Unable to connect to the server")

    def _tofu(self, call: ProcessCall) -> ProcessAnswer:
        verb = call.argv[1]
        if verb == self.tofu_failure:
            if self.tofu_error is not None:
                return ProcessAnswer(returncode=1, stderr=self.tofu_error)
            return ProcessAnswer(returncode=1, stderr=f"{verb} failed")
        if verb == "show":
            if self._refreshed and self.drift_show_error is not None:
                return ProcessAnswer(returncode=2, stderr=self.drift_show_error)
            if self._refreshed and self.drift_plan is not None:
                return ProcessAnswer(stdout=self.drift_plan)
            return ProcessAnswer(stdout=self.plan if "-json" in call.argv else "{}")
        if verb == "plan" and "-refresh-only" in call.argv:
            self._refreshed = True
            return ProcessAnswer(returncode=self.drift_returncode)
        return ProcessAnswer()

    def tofu(self, verb: str) -> list[ProcessCall]:
        return [c for c in self.fake.calls if c.argv[:2] == ("tofu", verb)]

    @property
    def fetches(self) -> list[ProcessCall]:
        return [c for c in self.fake.calls if c.argv[:2] == ("git", "fetch")]

    @property
    def verbs(self) -> list[str]:
        return [c.argv[1] for c in self.fake.calls if c.argv[0] == "tofu"]


@pytest.fixture
def host(process_fake: ProcessFake, checkout: Path, config: Callable[..., Any]) -> Host:
    config(
        tf={
            "converge_roots": {
                "tf/github/dan-petty": "dan-petty/infra",
                "tf/github/dan-petty-private": "dan-petty/homelab",
            },
            "converge_review_required_roots": ["tf/github/dan-petty-private"],
        }
    )
    return Host(process_fake, checkout)


@pytest.fixture
def run(checkout: Path, tmp_path: Path) -> Callable[[], Any]:
    """One run of the command on the checkout, with the backups under `tmp_path`."""
    return lambda: converge(checkout / ROOT, backup_dir=tmp_path / "backup")


# ── the counts of a plan ──────────────────────────────────────────────────────


def test_counts_parser_reads_imports_adds_changes_and_destroys() -> None:
    plan = _plan_json(
        ("a.import", ["no-op"], True),
        ("a.imported_and_changed", ["update"], True),
        ("a.changed", ["update"], False),
        ("a.new", ["create"], False),
        ("a.gone", ["delete"], False),
        ("a.replaced", ["delete", "create"], False),
        ("a.same", ["no-op"], False),
        ("a.read", ["read"], False),
    )

    assert parse_plan_counts(plan) == PlanCounts(
        imports=2,
        add=2,
        change=2,
        destroy=2,
        added=("a.new", "a.replaced"),
        changed=("a.imported_and_changed", "a.changed"),
        destroyed=("a.gone", "a.replaced"),
        imported=("a.import", "a.imported_and_changed"),
    )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        "[]",
        "null",
        "{}",
        '{"resource_changes": []}',
        '{"format_version": "1.2"}',
        '{"errors": ["x"], "format_version": "1.2"}',
    ],
)
def test_counts_parser_stops_on_text_that_is_no_plan(text: str) -> None:
    with pytest.raises(TFConvergeError) as caught:
        parse_plan_counts(text)

    assert caught.value.details["step"] == "show"


@pytest.mark.parametrize(
    "text",
    [
        '{"format_version": "1.2", "planned_values": {}}',
        '{"format_version": "1.2", "resource_changes": []}',
    ],
)
def test_counts_of_a_plan_with_no_changes_are_zero(text: str) -> None:
    assert parse_plan_counts(text) == PlanCounts()


def test_counts_rule_allows_imports_and_the_one_known_change() -> None:
    counts = parse_plan_counts(
        _plan_json(
            ("x.imported", ["no-op"], True),
            (EMPTY_RULE_ADDRESS, ["update"], True, _removal()),
        )
    )

    require_allowed_counts(counts)

    assert counts.change == 1
    assert refused_resources(counts) == []


@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ([("x.new", ["create"], False)], "add x.new"),
        ([("x.gone", ["delete"], False)], "destroy x.gone"),
        ([("x.swap", ["delete", "create"], False)], "add x.swap"),
        ([("x.other", ["update"], False)], "change x.other"),
        (
            [
                (
                    "github_actions_secret.token",
                    ["create"],
                    False,
                    {"type": "github_actions_secret"},
                )
            ],
            "add github_actions_secret.token",
        ),
        (
            [
                (
                    "github_actions_secret.token",
                    ["update"],
                    False,
                    {"type": "github_actions_secret"},
                )
            ],
            "change github_actions_secret.token",
        ),
        (
            [
                (
                    EMPTY_RULE_ADDRESS,
                    ["delete"],
                    False,
                    {"type": "github_repository_ruleset"},
                )
            ],
            f"destroy {EMPTY_RULE_ADDRESS}",
        ),
        (
            [
                (
                    EMPTY_RULE_ADDRESS,
                    ["delete", "create"],
                    False,
                    {"type": "github_repository_ruleset"},
                )
            ],
            f"destroy {EMPTY_RULE_ADDRESS}",
        ),
    ],
)
def test_counts_rule_stops_on_any_other_count(
    changes: list[tuple[str, list[str], bool]], named: str
) -> None:
    with pytest.raises(TFConvergeError) as caught:
        require_allowed_counts(parse_plan_counts(_plan_json(*changes)))

    assert named in str(caught.value)
    assert caught.value.details["step"] == "counts"


def test_counts_rule_allows_update_on_second_repository_ruleset(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    address = 'module.repository["github-workflows"].github_repository_ruleset.main'
    host.plan = _plan_json(
        (
            address,
            ["update"],
            False,
            {"type": "github_repository_ruleset", **_removal()},
        )
    )

    result = run()

    assert result.counts.change == 1
    assert len(host.tofu("apply")) == 1


def test_counts_rule_allows_github_repository_create(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    address = 'module.repository["new-repo"].github_repository.this'
    host.plan = _plan_json((address, ["create"], False, {"type": "github_repository"}))

    result = run()

    assert result.counts.add == 1
    assert len(host.tofu("apply")) == 1


def test_counts_rule_allows_vulnerability_alerts_update_and_create_but_refuses_delete() -> None:
    """`github_repository_vulnerability_alerts` permits create/update while deletes stay refused (#8899)."""
    address = 'module.repository["github-workflows"].github_repository_vulnerability_alerts.this'
    assert "github_repository_vulnerability_alerts" in CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES
    assert (
        refused_resources(
            parse_plan_counts(
                _plan_json(
                    (address, ["update"], False, {"type": "github_repository_vulnerability_alerts"})
                )
            )
        )
        == []
    )
    assert (
        refused_resources(
            parse_plan_counts(
                _plan_json(
                    (address, ["create"], False, {"type": "github_repository_vulnerability_alerts"})
                )
            )
        )
        == []
    )
    assert refused_resources(
        parse_plan_counts(
            _plan_json(
                (address, ["delete"], False, {"type": "github_repository_vulnerability_alerts"})
            )
        )
    ) == [f"destroy {address}"]


VARIABLE_ADDRESS = 'module.repository["devops-cli"].github_actions_variable.client_id'


def test_counts_rule_allows_actions_variable_update_but_refuses_delete() -> None:
    """`github_actions_variable` permits create and update while deletes stay refused (#10350)."""
    assert "github_actions_variable" in CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES
    for action in (["create"], ["update"]):
        counts = parse_plan_counts(
            _plan_json((VARIABLE_ADDRESS, action, False, {"type": "github_actions_variable"}))
        )
        assert refused_resources(counts) == []
        require_allowed_counts(counts)
    updated = parse_plan_counts(
        _plan_json((VARIABLE_ADDRESS, ["update"], False, {"type": "github_actions_variable"}))
    )
    assert updated.change == 1
    deleted = parse_plan_counts(
        _plan_json((VARIABLE_ADDRESS, ["delete"], False, {"type": "github_actions_variable"}))
    )
    assert refused_resources(deleted) == [f"destroy {VARIABLE_ADDRESS}"]
    replaced = _plan_json(
        (VARIABLE_ADDRESS, ["delete", "create"], False, {"type": "github_actions_variable"})
    )
    assert f"destroy {VARIABLE_ADDRESS}" in refused_resources(parse_plan_counts(replaced))


def test_converge_applies_an_actions_variable_update(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.plan = _plan_json(
        (VARIABLE_ADDRESS, ["update"], False, {"type": "github_actions_variable"})
    )

    result = run()

    assert result.counts.change == 1
    assert len(host.tofu("apply")) == 1


def test_converge_refuses_an_actions_variable_delete(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.plan = _plan_json(
        (VARIABLE_ADDRESS, ["delete"], False, {"type": "github_actions_variable"})
    )

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert VARIABLE_ADDRESS in str(caught.value)
    assert host.tofu("apply") == []


RELEASE_ENVIRONMENT_TYPES = (
    (
        "github_repository_environment_deployment_policy",
        'module.repository["devops-cli"].github_repository_environment_deployment_policy.release',
    ),
    (
        "github_actions_environment_variable",
        'module.repository["devops-cli"].github_actions_environment_variable.release_client_id',
    ),
)


@pytest.mark.parametrize(("resource_type", "address"), RELEASE_ENVIRONMENT_TYPES)
def test_counts_rule_allows_release_environment_types_but_refuses_delete_and_replace(
    resource_type: str, address: str
) -> None:
    """The release environment policy and variable apply on create and update (#10512)."""
    assert resource_type in CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES
    for action in (["create"], ["update"]):
        counts = parse_plan_counts(_plan_json((address, action, False, {"type": resource_type})))
        assert refused_resources(counts) == []
        require_allowed_counts(counts)
    deleted = parse_plan_counts(_plan_json((address, ["delete"], False, {"type": resource_type})))
    assert refused_resources(deleted) == [f"destroy {address}"]
    replaced = parse_plan_counts(
        _plan_json((address, ["delete", "create"], False, {"type": resource_type}))
    )
    assert f"destroy {address}" in refused_resources(replaced)


def test_counts_rule_allows_the_release_environment_resources_create() -> None:
    counts = parse_plan_counts(
        _plan_json(
            *(
                (address, ["create"], False, {"type": resource_type})
                for resource_type, address in RELEASE_ENVIRONMENT_TYPES
            )
        )
    )

    assert refused_resources(counts) == []
    assert counts.add == 2
    require_allowed_counts(counts)


def test_converge_applies_the_release_environment_resources_create(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.plan = _plan_json(
        *(
            (address, ["create"], False, {"type": resource_type})
            for resource_type, address in RELEASE_ENVIRONMENT_TYPES
        )
    )

    result = run()

    assert result.counts.add == 2
    assert len(host.tofu("apply")) == 1


@pytest.mark.parametrize(("resource_type", "address"), RELEASE_ENVIRONMENT_TYPES)
def test_converge_refuses_a_release_environment_resource_delete(
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    resource_type: str,
    address: str,
) -> None:
    host.plan = _plan_json((address, ["delete"], False, {"type": resource_type}))

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert address in str(caught.value)
    assert host.tofu("apply") == []


@pytest.mark.parametrize(
    ("resource_type", "address"),
    [
        (
            "github_repository_environment",
            'module.repository["devops-cli"].github_repository_environment.release',
        ),
        (
            "github_workflow_repository_permissions",
            'module.repository["devops-cli"].github_workflow_repository_permissions.this',
        ),
    ],
)
def test_counts_rule_allows_environment_and_workflow_permissions_but_refuses_delete(
    resource_type: str, address: str
) -> None:
    """The environment and the workflow permissions of a repository apply on create and update (#7497)."""
    for action in (["create"], ["update"]):
        plan = _plan_json((address, action, False, {"type": resource_type}))
        assert refused_resources(parse_plan_counts(plan)) == []
    deleted = _plan_json((address, ["delete"], False, {"type": resource_type}))
    assert refused_resources(parse_plan_counts(deleted)) == [f"destroy {address}"]
    replaced = _plan_json((address, ["delete", "create"], False, {"type": resource_type}))
    assert f"destroy {address}" in refused_resources(parse_plan_counts(replaced))


def test_converge_applies_an_environment_create(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    environment = 'module.repository["devops-cli"].github_repository_environment.release'
    host.plan = _plan_json(
        (environment, ["create"], False, {"type": "github_repository_environment"})
    )

    result = run()

    assert result.counts.add == 1
    assert len(host.tofu("apply")) == 1


def test_converge_refuses_a_repository_webhook_create(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    webhook = 'module.repository["devops-cli"].github_repository_webhook.this'
    host.plan = _plan_json((webhook, ["create"], False, {"type": "github_repository_webhook"}))

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert webhook in str(caught.value)
    assert host.tofu("apply") == []


def test_counts_rule_reads_allowed_types_from_constant(
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from devops_cli.tf import converge as converge_mod

    monkeypatch.setattr(converge_mod, "CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES", ())
    host.plan = _plan_json(
        (
            EMPTY_RULE_ADDRESS,
            ["update"],
            True,
            {"type": "github_repository_ruleset", **_removal()},
        )
    )

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert EMPTY_RULE_ADDRESS in str(caught.value)
    assert host.tofu("apply") == []


# ── the run: pass conditions and order ────────────────────────────────────────


def test_an_agent_runs_every_step_in_order(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    github_api: GitHubApiFake,
) -> None:
    result = run()

    assert rulesets.writes == [
        "POST devops-cli quality",
        "PUT devops-cli main",
        "POST devtools quality",
        "PUT devtools main",
    ]
    assert host.verbs == ["init", "plan", "show", "apply", "plan", "show"]
    plan, apply = host.tofu("plan")[0], host.tofu("apply")[0]
    out = plan.argv[plan.argv.index("-out") + 1]
    assert apply.argv == ("tofu", "apply", "-no-color", out)
    assert Path(out).name == "converge.tfplan"
    assert Path(out).parent != host.checkout
    assert [(m.repo, m.moved) for m in result.moves if m.moved] == [
        ("devops-cli", ("code_quality", "code_coverage")),
        ("devtools", ("code_quality",)),
    ]
    assert result.counts.imports == 2
    assert not any(request.method == "DELETE" for request in github_api.sent)


def test_only_the_apply_gets_time_to_save_the_state_after_an_interrupt(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """A Ctrl+C or the time limit in the apply must not lose a resource in flight."""
    run()

    graces = {
        call.argv[1]: call.interrupt_grace for call in host.fake.calls if call.argv[0] == "tofu"
    }
    assert graces == {
        "init": None,
        "plan": None,
        "show": None,
        "apply": DEFAULT_TF_INTERRUPT_GRACE_SECONDS,
    }


def test_the_run_gives_tofu_the_token_and_the_kube_settings(
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("KUBECONFIG", raising=False)
    run()

    env = host.tofu("apply")[0].env or {}
    assert env["KUBE_CTX"] == "homelab"
    assert env["KUBE_CONFIG_PATH"].endswith("/.kube/config")
    assert env["GITHUB_TOKEN"]
    assert (host.tofu("plan")[0].env or {}) == env
    assert [c.cwd for c in host.fake.calls if c.argv[0] == "tofu"] == [host.checkout / ROOT] * 6


def test_the_move_creates_quality_with_the_branch_condition_and_leaves_main_whole(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    before = copy.deepcopy(rulesets.named("devops-cli", "main"))
    assert before is not None

    run()

    quality = rulesets.named("devops-cli", "quality")
    main = rulesets.named("devops-cli", "main")
    assert quality is not None
    assert main is not None
    assert quality["enforcement"] == "active"
    assert quality["bypass_actors"] == []
    assert quality["conditions"] == before["conditions"]
    assert quality["target"] == before["target"]
    assert quality["rules"] == [CODE_QUALITY, CODE_COVERAGE]
    assert main["rules"] == [OTHER_RULE]
    assert {k: main[k] for k in ("name", "target", "enforcement", "conditions")} == {
        k: before[k] for k in ("name", "target", "enforcement", "conditions")
    }


def test_the_move_saves_the_old_main_before_the_first_write(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any], tmp_path: Path
) -> None:
    before = copy.deepcopy(rulesets.named("devops-cli", "main"))
    assert before is not None
    saved_file = tmp_path / "backup" / f"devops-cli-main-{before['id']}.json"
    seen: list[dict[str, Any] | None] = []
    rulesets.before_write = lambda: seen.append(
        json.loads(saved_file.read_text()) if saved_file.exists() else None
    )

    run()

    assert seen[0] == before  # the file held the old main when the first write arrived
    assert json.loads(saved_file.read_text()) == before


def test_the_backup_folder_lies_under_the_user_data_root_outside_any_checkout(
    host: Host,
    rulesets: RulesetApi,
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    data = tmp_path / "user-data"
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(data))
    monkeypatch.chdir(checkout)  # a run that starts inside the checkout of infra

    converge(checkout / ROOT)

    assert backup_folder() == user_data_root() / "ruleset-backup"
    saved = sorted(p.name.rsplit("-main-", 1)[0] for p in backup_folder().iterdir())
    assert saved == ["devops-cli", "devtools"]
    assert not list(checkout.rglob("ruleset-backup"))
    assert not list(checkout.rglob("*.json"))
    # The second run, after the backup exists, passes the same checks and writes nothing.
    writes = list(rulesets.writes)
    converge(checkout / ROOT)
    assert rulesets.writes == writes


def test_a_second_run_after_a_run_that_failed_at_the_plan_finishes_it(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.tofu_failure = "plan"
    with pytest.raises(TFConvergeError, match="plan stopped"):
        run()
    moved = list(rulesets.writes)
    host.tofu_failure = None

    run()

    assert rulesets.writes == moved  # the move stays done: the second run writes no ruleset
    assert len(host.tofu("apply")) == 1


def test_a_run_that_stopped_at_the_counts_leaves_the_move_done_and_says_so(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.plan = _plan_json(("x.new", ["create"], False))

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "stays done" in str(caught.value)
    assert rulesets.named("devops-cli", "quality") is not None
    assert rulesets.named("devops-cli", "main")["rules"] == [OTHER_RULE]  # type: ignore[index]


# ── a run that stops half way through the move ────────────────────────────────


def test_a_put_that_fails_after_the_post_keeps_each_rule_and_the_next_run_finishes(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.refuse_puts = 1

    with pytest.raises(DevOpsCLIError, match="Validation Failed"):
        run()

    # quality exists, and main still holds both moved rules: each rule is enforced twice, none zero.
    assert rulesets.writes == ["POST devops-cli quality", "PUT devops-cli main"]
    assert [r["type"] for r in rulesets.named("devops-cli", "quality")["rules"]] == [  # type: ignore[index]
        "code_quality",
        "code_coverage",
    ]
    assert CODE_QUALITY in rulesets.named("devops-cli", "main")["rules"]  # type: ignore[index]
    assert host.verbs == []

    run()

    # The next run reuses quality (no second POST for devops-cli) and finishes the move.
    assert rulesets.writes[2:] == [
        "PUT devops-cli main",
        "POST devtools quality",
        "PUT devtools main",
    ]
    assert rulesets.named("devops-cli", "main")["rules"] == [OTHER_RULE]  # type: ignore[index]
    assert len(host.tofu("apply")) == 1


def test_a_put_that_the_read_back_does_not_confirm_is_repeated_by_the_next_run(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.drop_on_put = False
    with pytest.raises(TFConvergeError, match="still holds"):
        run()
    rulesets.drop_on_put = True

    run()

    assert rulesets.writes == [
        "POST devops-cli quality",
        "PUT devops-cli main",
        "PUT devops-cli main",
        "POST devtools quality",
        "PUT devtools main",
    ]
    assert len(host.tofu("apply")) == 1


def test_a_stop_in_a_later_repository_leaves_the_earlier_move_done_and_the_next_run_resumes(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.add("devtools", "quality", [CODE_QUALITY], enforcement="disabled")

    with pytest.raises(TFConvergeError, match="enforcement disabled"):
        run()

    assert rulesets.named("devops-cli", "main")["rules"] == [OTHER_RULE]  # type: ignore[index]
    assert rulesets.named("devtools", "main")["rules"] == [CODE_QUALITY, OTHER_RULE]  # type: ignore[index]
    rulesets.named("devtools", "quality")["enforcement"] = "active"  # type: ignore[index]

    run()

    assert rulesets.named("devtools", "main")["rules"] == [OTHER_RULE]  # type: ignore[index]
    assert len(host.tofu("apply")) == 1


def test_a_second_run_writes_nothing_to_github(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    run()
    first = list(rulesets.writes)

    second = run()

    assert rulesets.writes == first
    assert all(move.skipped for move in second.moves)
    assert host.tofu("apply")  # the plan still runs and applies: the apply is the idempotent part


def test_an_existing_quality_with_the_rules_is_kept(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.add("devops-cli", "quality", [CODE_QUALITY, CODE_COVERAGE])

    run()

    assert rulesets.writes[:2] == ["PUT devops-cli main", "POST devtools quality"]
    assert rulesets.named("devops-cli", "main")["rules"] == [OTHER_RULE]  # type: ignore[index]


def test_an_existing_quality_that_lacks_a_rule_stops_before_any_write(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.add("devops-cli", "quality", [CODE_QUALITY])

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "code_coverage" in str(caught.value)
    assert caught.value.details["step"] == "move"
    assert rulesets.writes == []
    assert host.tofu("apply") == []


def test_an_existing_quality_with_other_parameters_stops_before_any_write(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.add(
        "devops-cli",
        "quality",
        [{"type": "code_quality", "parameters": {"severity": "all"}}, CODE_COVERAGE],
    )

    with pytest.raises(TFConvergeError, match="code_quality"):
        run()

    assert rulesets.writes == []


@pytest.mark.parametrize(
    ("fields", "word"),
    [
        ({"enforcement": "disabled"}, "enforcement disabled"),
        ({"enforcement": "evaluate"}, "enforcement evaluate"),
        (
            {"conditions": {"ref_name": {"include": ["refs/heads/dev"], "exclude": []}}},
            "conditions",
        ),
        (
            {"bypass_actors": [{"actor_id": 5, "actor_type": "Team", "bypass_mode": "always"}]},
            "bypass actor",
        ),
    ],
)
def test_an_existing_quality_that_is_not_in_force_for_the_same_branches_stops_before_any_write(
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    fields: dict[str, Any],
    word: str,
) -> None:
    rulesets.add("devops-cli", "quality", [CODE_QUALITY, CODE_COVERAGE], **fields)

    with pytest.raises(TFConvergeError, match=word) as caught:
        run()

    assert caught.value.details["step"] == "move"
    assert rulesets.writes == []
    assert CODE_QUALITY in rulesets.named("devops-cli", "main")["rules"]  # type: ignore[index]
    assert host.tofu("apply") == []


def test_a_main_that_still_holds_a_rule_after_the_write_stops_the_run(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    rulesets.drop_on_put = False

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "still holds" in str(caught.value)
    assert host.tofu("init") == []


# ── the stops ─────────────────────────────────────────────────────────────────


def test_counts_that_are_not_allowed_stop_before_the_apply(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.plan = _plan_json(
        ("x.new", ["create"], False), (EMPTY_RULE_ADDRESS, ["update"], True, _removal())
    )

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert caught.value.details["step"] == "counts"
    assert host.tofu("apply") == []
    assert host.verbs == ["init", "plan", "show"]


@pytest.mark.parametrize(
    "origin",
    [
        "git@github.com:dan-petty/infra.git",
        "https://github.com/dan-petty/infra",
        "https://github.com/Dan-Petty/infra.git",
        "ssh://git@github.com/dan-petty/infra.git",
        "https://x-access-token:secret@github.com/dan-petty/infra.git",
    ],
)
def test_each_spelling_of_the_origin_of_the_repository_passes(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any], origin: str
) -> None:
    host.git["origin"] = origin

    run()

    assert len(host.tofu("apply")) == 1


@pytest.mark.parametrize(
    "origin",
    [
        "/srv/x/dan-petty/infra",
        "file:///srv/x/dan-petty/infra.git",
        "../dan-petty/infra",
        "https://evil.example/dan-petty/infra.git",
        "http://github.com/dan-petty/infra.git",
        "git://github.com/dan-petty/infra.git",
        "ssh://git@evil.example/dan-petty/infra.git",
        "git@evil.example:dan-petty/infra.git",
        "https://github.com.evil.example/dan-petty/infra.git",
        "https://github.com@evil.example/dan-petty/infra.git",
        "https://evil.example/github.com/dan-petty/infra",
    ],
)
def test_an_origin_on_another_host_scheme_or_path_is_refused_with_no_secret_in_the_message(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    origin: str,
) -> None:
    host.git["origin"] = origin

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert caught.value.details["step"] == "preflight"
    assert "dan-petty/infra on" in str(caught.value)
    assert rulesets.writes == []
    assert host.verbs == []


def test_the_message_for_an_origin_hides_the_password_of_the_url(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.git["origin"] = "https://user:hunter2@evil.example/dan-petty/infra.git"

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "hunter2" not in str(caught.value)
    assert "user:" not in str(caught.value)
    assert str(caught.value).count("dan-petty/infra.git") == 1


def test_the_run_fetches_origin_main_before_it_compares_the_head(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    run()

    assert [c.argv for c in host.fetches] == [("git", "fetch", "--quiet", "origin", "main")]
    calls = [c.argv for c in host.fake.calls]
    assert calls.index(host.fetches[0].argv) < calls.index(("git", "rev-parse", "origin/main"))


def test_a_failed_fetch_refuses_the_run_before_any_write(
    agent_caller: None, host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.fetch_returncode = 128

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "git fetch failed" in str(caught.value)
    assert "unable to access" in str(caught.value)
    assert caught.value.details["step"] == "preflight"
    assert rulesets.writes == []
    assert host.verbs == []


@pytest.mark.parametrize(
    "path",
    [
        "tf/github/dan-petty/terraform.tfvars",
        "tf/github/dan-petty/x.auto.tfvars",
        "tf/github/dan-petty/x.auto.tfvars.json",
        "tf/github/dan-petty/my vars.auto.tfvars",
        "tf/github/dan-petty/é.auto.tfvars",
    ],
)
def test_an_ignored_file_makes_the_tree_not_clean(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    path: str,
) -> None:
    host.git["status"] = f"!! {path}\0"

    with pytest.raises(TFConvergeError, match="ignored files") as caught:
        run()

    assert path in str(caught.value)
    assert "move the file" in str(caught.value).lower()
    assert "new clone" in str(caught.value).lower()
    assert rulesets.writes == []
    assert host.verbs == []


@pytest.mark.parametrize(
    "status",
    [
        "!! .venv/.lock\0!! .venv/.gitignore\0!! .kube/config\0",
        "!! .ansible/\0",
        "!! tf/github/dan-petty/.terraform/\0!! .terraform/providers/x\0",
    ],
)
def test_an_ignored_file_outside_the_folder_of_the_root_passes(
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    status: str,
) -> None:
    host.git["status"] = status

    run()

    assert len(host.tofu("apply")) == 1


@pytest.mark.parametrize(
    "entry",
    [
        " M README.md\0",
        "?? k8s/x.yaml\0",
        "R  new.tf\0old.tf\0",
    ],
)
def test_a_change_or_untracked_file_outside_the_folder_of_the_root_stops(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    entry: str,
) -> None:
    host.git["status"] = entry

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert entry.split("\0")[0][3:] in str(caught.value)
    assert rulesets.writes == []
    assert host.verbs == []


def test_a_leading_space_of_a_change_keeps_the_first_character_of_its_path(
    agent_caller: None, host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.git["status"] = " M README.md\0"

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "(README.md)" in str(caught.value)
    assert "(EADME.md)" not in str(caught.value)


def test_the_folder_of_tofu_init_does_not_make_the_tree_dirty(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.git["status"] = "!! tf/github/dan-petty/.terraform/\0!! .terraform/providers/x\0"

    run()

    assert len(host.tofu("apply")) == 1


def test_the_one_allowed_change_goes_through_to_the_apply(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.plan = _plan_json((EMPTY_RULE_ADDRESS, ["update"], True, _removal()))

    result = run()

    assert result.counts.change == 1
    assert len(host.tofu("apply")) == 1


@pytest.mark.parametrize("verb", ["init", "plan", "show"])
def test_a_failed_tofu_step_stops_before_the_apply(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any], verb: str
) -> None:
    host.tofu_failure = verb

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert caught.value.details["step"] == verb
    assert host.tofu("apply") == []


def test_a_failed_apply_stops_before_the_drift_check(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.tofu_failure = "apply"

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert caught.value.details["step"] == "apply"
    assert host.verbs == ["init", "plan", "show", "apply"]


def test_each_converge_step_runs_tofu_with_no_color(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """OpenTofu takes `-no-color` directly after the subcommand, so each step passes it there."""
    run()

    steps = [c for c in host.fake.calls if c.argv[0] == "tofu"][:4]
    assert [c.argv[1] for c in steps] == ["init", "plan", "show", "apply"]
    assert all(c.argv[2] == "-no-color" for c in steps)


def test_a_failed_converge_step_keeps_both_error_messages_and_addresses(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """The detail holds the cause of each failed diagnostic, not its location alone."""
    host.tofu_failure = "apply"
    host.tofu_error = TOFU_TWO_ERRORS

    with pytest.raises(TFConvergeError) as caught:
        run()

    message = str(caught.value)
    assert message.count("local-exec provisioner error") == 2
    assert "terraform_data.one" in message
    assert "terraform_data.two" in message


def test_a_failed_converge_step_keeps_the_explanation_of_an_error(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """The paragraph after the source lines holds the cause as often as the message line does."""
    host.tofu_failure = "apply"
    host.tofu_error = TOFU_EXPLANATION_ERROR

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "no file exists at" in str(caught.value)


def test_a_failed_converge_step_holds_no_ansi_escape_sequence(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.tofu_failure = "apply"
    host.tofu_error = TOFU_COLORED_ERROR

    with pytest.raises(TFConvergeError) as caught:
        run()

    message = str(caught.value)
    assert "local-exec provisioner error" in message
    assert "terraform_data.one" in message
    assert "\x1b" not in message


def test_a_failed_converge_step_redacts_its_detail(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.tofu_failure = "apply"
    host.tofu_error = (
        "Error: the token ghp_supersecrettoken1234567890abcdefghijklmn is refused\n"
        "\n"
        "Error: cannot clone https://someone:the-password@example.com/org/repo.git\n"
    )

    with pytest.raises(TFConvergeError) as caught:
        run()

    message = str(caught.value)
    assert "<masked-github-token>" in message
    assert "<masked-user>:<masked-password>" in message
    for value in ("supersecrettoken", "ghp_supersecrettoken", "someone", "the-password"):
        assert value not in message


def test_a_failed_converge_step_with_no_error_line_keeps_the_last_five_lines(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.tofu_failure = "apply"
    host.tofu_error = "".join(f"line {n} of the step\n" for n in range(1, 9))

    with pytest.raises(TFConvergeError) as caught:
        run()

    message = str(caught.value)
    assert "line 8 of the step" in message
    assert "line 4 of the step" in message
    assert "line 3 of the step" not in message


GITHUB_PROVIDER = "registry.opentofu.org/integrations/github"

TOFU_TWO_ERRORS = (
    "Error: local-exec provisioner error\n"
    "\n"
    "  with terraform_data.one,\n"
    '  on main.tf line 2, in resource "terraform_data" "one":\n'
    '   2:   provisioner "local-exec" {\n'
    "\n"
    "Error running command 'exit 1': exit status 1. Output:\n"
    "\n"
    "Error: local-exec provisioner error\n"
    "\n"
    "  with terraform_data.two,\n"
    '  on main.tf line 8, in resource "terraform_data" "two":\n'
    '   8:   provisioner "local-exec" {\n'
    "\n"
    "Error running command 'exit 1': exit status 1. Output:\n"
)

TOFU_EXPLANATION_ERROR = (
    "Error: Invalid function argument\n"
    "\n"
    '  on main.tf line 9, in resource "terraform_data" "one":\n'
    '   9:   input = file("${path.module}/absent.txt")\n'
    "\n"
    'Invalid value for "path" parameter: no file exists at "./absent.txt"; this function works\n'
    "only with files that are distributed as part of the configuration source code.\n"
)

TOFU_COLORED_ERROR = (
    "\x1b[31m│\x1b[0m \x1b[0m\x1b[1m\x1b[31mError: \x1b[0m"
    "\x1b[0m\x1b[1mlocal-exec provisioner error\x1b[0m\n"
    "\x1b[31m│\x1b[0m \x1b[0m\x1b[0m  with terraform_data.one,\n"
)


def _drift_plan(
    *fields: dict[str, Any], kind: str = "github_repository_ruleset", output: str = "no-op"
) -> str:
    """The saved refresh-only plan of the drift check. It holds one `resource_drift` entry of type
    `kind` of integrations/github for each item of `fields`, whose `after` differs from its `before`
    in those fields. It also holds one output change with the action `output`."""
    before = _ruleset_fields([])
    return json.dumps(
        {
            "format_version": "1.2",
            "resource_drift": [
                {
                    "address": f'module.repository["{repo}"].{kind}.main',
                    "type": kind,
                    "provider_name": GITHUB_PROVIDER,
                    "change": {"actions": ["update"], "before": before, "after": {**before, **f}},
                }
                for repo, f in zip(REPOS, fields, strict=False)
            ],
            "output_changes": {"ids": {"actions": [output]}},
        }
    )


def test_drift_that_remains_after_the_apply_is_an_error(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.drift_returncode = 2
    host.drift_plan = _drift_plan({"etag": "new", "enforcement": "disabled"})

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert caught.value.details["step"] == "drift"
    assert "enforcement" in str(caught.value)


def test_an_etag_only_github_drift_after_the_apply_is_no_error(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """The drift check uses the rule of `devops tf drift`. An entry of integrations/github whose
    only changed attribute is `etag` does not count, also when the refresh plan exits 2 (#9748)."""
    host.drift_returncode = 2
    host.drift_plan = _drift_plan({"etag": "new"}, {"etag": "newer"})

    result = run()

    assert result.applied is True
    assert host.verbs[-2:] == ["plan", "show"]


def test_a_stale_alerts_copy_after_the_apply_is_no_error(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """The drift check uses the rule of `devops tf drift`. An entry of type `github_repository` of
    integrations/github whose only changed attribute is `vulnerability_alerts` does not count, also
    when the refresh plan exits 2 (#9821)."""
    host.drift_returncode = 2
    host.drift_plan = _drift_plan({"vulnerability_alerts": True}, kind="github_repository")

    result = run()

    assert result.applied is True
    assert host.verbs[-2:] == ["plan", "show"]


def test_an_ignored_drift_entry_after_the_apply_is_printed_with_its_reason(
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The run prints each ignored entry with its address and its reason, so the output tells why
    the drift check passed (#9821)."""
    host.drift_returncode = 2
    host.drift_plan = _drift_plan({"vulnerability_alerts": True}, kind="github_repository")

    run()

    out = " ".join(capsys.readouterr().out.split())
    assert 'module.repository["' + REPOS[0] + '"].github_repository.main' in out
    assert "github_repository_vulnerability_alerts" in out


def test_an_output_change_after_the_apply_is_an_error(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.drift_returncode = 2
    host.drift_plan = _drift_plan({"etag": "new"}, output="update")

    with pytest.raises(TFConvergeError, match="ids") as caught:
        run()

    assert caught.value.details["step"] == "drift"


def test_a_saved_drift_plan_that_cannot_be_shown_is_an_error(
    host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    """When `tofu show -json <plan file>` of the drift check exits 2, the plan error stops the run.
    The exit code 2 alone does not pass as a plan without drift (#9748)."""
    host.drift_returncode = 2
    host.drift_show_error = "broken saved plan"

    with pytest.raises(TFConvergeError, match="broken saved plan") as caught:
        run()

    assert caught.value.details["step"] == "drift"


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"branch": "feature"}, "branch main"),
        ({"head": "b" * 40}, "is not origin/main"),
        ({"status": " M main.tf\0"}, "clean tree"),
        ({"status": "?? extra.tf\0"}, "untracked"),
        ({"origin": "https://github.com/someone/infra.git"}, "someone/infra"),
        ({"origin": ""}, "none"),
    ],
)
def test_an_agent_is_refused_unless_the_checkout_is_main_at_origin_and_clean(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    change: dict[str, str],
    word: str,
) -> None:
    host.git.update(change)

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert word in str(caught.value)
    assert caught.value.details["step"] == "preflight"
    assert rulesets.writes == []
    assert host.verbs == []


@pytest.mark.parametrize("relative", ["tf/github/other", "tf"])
def test_an_agent_is_refused_on_a_root_outside_the_allowlist(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    checkout: Path,
    tmp_path: Path,
    relative: str,
) -> None:
    other = checkout / relative
    other.mkdir(parents=True, exist_ok=True)

    with pytest.raises(TFConvergeError) as caught:
        converge(other, backup_dir=tmp_path / "backup")

    assert ROOT in str(caught.value)
    assert rulesets.writes == []
    assert host.verbs == []


def test_a_folder_that_is_no_checkout_is_refused(
    agent_caller: None, host: Host, rulesets: RulesetApi, tmp_path: Path
) -> None:
    host.git["toplevel"] = ""

    with pytest.raises(TFConvergeError, match="does not run on"):
        converge(tmp_path, backup_dir=tmp_path / "backup")

    assert rulesets.writes == []


def test_a_token_that_github_refuses_stops_before_any_write(
    agent_caller: None,
    host: Host,
    github_api: GitHubApiFake,
    run: Callable[[], Any],
) -> None:
    api = RulesetApi(github_api, fail_token=True)
    api.add("devops-cli", "main", [CODE_QUALITY])

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "GitHub token" in str(caught.value)
    assert api.writes == []
    assert host.verbs == []


def test_a_kube_context_that_cannot_reach_the_state_stops_before_any_write(
    agent_caller: None, host: Host, rulesets: RulesetApi, run: Callable[[], Any]
) -> None:
    host.kube_ok = False

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert "tofu-state" in str(caught.value)
    assert rulesets.writes == []
    assert host.verbs == []


def test_placeholder_values_in_the_environment_count_as_unset(
    host: Host,
) -> None:
    env = kube_env({"KUBE_CTX": "<context>", "KUBE_CONFIG_PATH": "..."})

    assert env["KUBE_CTX"] == "homelab"
    assert env["KUBE_CONFIG_PATH"].endswith("/.kube/config")
    assert kube_env({"KUBE_CTX": "lab", "KUBE_CONFIG_PATH": "/k/config"}) == {
        "KUBE_CTX": "lab",
        "KUBE_CONFIG_PATH": "/k/config",
    }


def test_several_kubeconfig_files_still_find_the_current_context(host: Host) -> None:
    env = kube_env({"KUBECONFIG": "/k/one:/k/two"})

    assert env == {"KUBE_CONFIG_PATHS": "/k/one:/k/two", "KUBE_CTX": "homelab"}


# ── the dry run ───────────────────────────────────────────────────────────────


def test_a_dry_run_checks_the_checkout_and_writes_nothing(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    github_api: GitHubApiFake,
    checkout: Path,
) -> None:
    result = runner.invoke(app, ["converge", "--dry-run", str(checkout / ROOT)])

    assert result.exit_code == 0, result.output
    assert github_api.sent == []
    assert rulesets.writes == []
    assert host.verbs == []
    assert not any(c.argv[:2] == ("git", "fetch") for c in host.fake.calls)
    assert "POST /repos/dan-petty/<repo>/rulesets" in result.output
    assert "PUT /repos/dan-petty/<repo>/rulesets/<main id>" in result.output
    assert "tofu apply" in result.output
    assert "devops-cli, devtools, danielpetty.com" in result.output


def test_a_dry_run_on_a_dirty_checkout_is_refused(
    agent_caller: None, host: Host, checkout: Path
) -> None:
    host.git["status"] = " M main.tf\0"

    result = runner.invoke(app, ["converge", "--dry-run", str(checkout / ROOT)])

    assert result.exit_code != 0


# ── what stays refused ────────────────────────────────────────────────────────


def test_the_generic_gh_api_guard_still_refuses_an_agent_ruleset_write(
    agent_caller: None,
) -> None:
    for method, endpoint in (
        ("POST", "repos/dan-petty/devops-cli/rulesets"),
        ("PUT", "repos/dan-petty/devops-cli/rulesets/101"),
        ("DELETE", "repos/dan-petty/devops-cli/rulesets/101"),
    ):
        with pytest.raises(GitHubApiAccessRefusedError, match="rulesets"):
            require_gh_api_access(method, endpoint)


def test_tf_apply_on_the_root_is_still_refused_for_an_agent(
    agent_caller: None, checkout: Path
) -> None:
    for action in ("apply", "destroy"):
        with pytest.raises(TFAccessRefusedError, match=f"cannot run {action}"):
            require_agent_access(checkout / ROOT, action=action)


# ── private homelab root with saved-plan review gate (#8902) ──────────────────


PRIVATE_ROOT = "tf/github/dan-petty-private"
PRIVATE_PLAN_BYTES = b"saved-private-plan-v1"
PRIVATE_PLAN_SHA256 = hashlib.sha256(PRIVATE_PLAN_BYTES).hexdigest()


@pytest.fixture
def private_checkout(tmp_path: Path) -> Path:
    """A clean checkout of `dan-petty/homelab` holding `tf/github/dan-petty-private`."""
    root = tmp_path / "homelab" / PRIVATE_ROOT
    root.mkdir(parents=True)
    (root / ".terraform").mkdir()
    (root / "repositories.yaml").write_text("homelab:\n  visibility: private\n")
    return tmp_path / "homelab"


@pytest.fixture
def private_host(
    process_fake: ProcessFake, private_checkout: Path, github_api: GitHubApiFake
) -> tuple[Host, RulesetApi]:
    """Process and GitHub fakes configured for `dan-petty/homelab`."""
    host = Host(process_fake, private_checkout)
    host.git["origin"] = "https://github.com/dan-petty/homelab.git"
    host.plan = _plan_json(
        ('module.repository["homelab"].github_repository.this', ["no-op"], True),
        (
            'module.repository["homelab"].github_repository_ruleset.main',
            ["update"],
            False,
            _removal(),
        ),
    )

    def _tofu_with_plan_file(call: ProcessCall) -> ProcessAnswer:
        if call.argv[:2] == ("tofu", "plan") and "-out" in call.argv:
            out_path = Path(call.argv[call.argv.index("-out") + 1])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(PRIVATE_PLAN_BYTES)
        return host._tofu(call)

    process_fake.answer("tofu", _tofu_with_plan_file)
    api = RulesetApi(github_api)
    api.add("homelab", "main", [OTHER_RULE])
    return host, api


def test_private_root_requires_clean_homelab_main_checkout(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    tmp_path: Path,
) -> None:
    host, api = private_host
    host.git["origin"] = "https://github.com/dan-petty/infra.git"

    with pytest.raises(TFConvergeError, match="dan-petty/homelab"):
        converge(
            private_checkout / PRIVATE_ROOT,
            backup_dir=tmp_path / "backup",
            plan_dir=tmp_path / "plans",
        )

    assert api.writes == []
    assert host.verbs == []


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"branch": "feat/1-x"}, "branch main"),
        ({"head": "b" * 40}, "origin/main"),
        ({"status": " M repositories.yaml\0"}, "clean tree"),
        ({"status": "!! tf/github/dan-petty-private/terraform.tfvars\0"}, "terraform.tfvars"),
    ],
)
def test_private_root_is_refused_unless_homelab_checkout_is_clean_main_at_origin(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    tmp_path: Path,
    change: dict[str, str],
    word: str,
) -> None:
    host, api = private_host
    host.git.update(change)

    with pytest.raises(TFConvergeError, match=word):
        converge(
            private_checkout / PRIVATE_ROOT,
            backup_dir=tmp_path / "backup",
            plan_dir=tmp_path / "plans",
        )

    assert api.writes == []
    assert host.verbs == []


def test_private_root_first_run_saves_plan_prints_changes_and_stops_without_applying(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    tmp_path: Path,
) -> None:
    host, _api = private_host
    plan_dir = tmp_path / "plans"

    result = converge(
        private_checkout / PRIVATE_ROOT,
        backup_dir=tmp_path / "backup",
        plan_dir=plan_dir,
    )

    assert result.applied is False
    assert result.plan_file is not None
    assert result.plan_file.parent == plan_dir
    assert not result.plan_file.is_relative_to(private_checkout)
    assert result.plan_file.read_bytes() == PRIVATE_PLAN_BYTES
    assert result.plan_sha256 == PRIVATE_PLAN_SHA256
    assert host.verbs == ["init", "plan", "show"]


def test_private_root_cli_first_run_outputs_changes_path_and_sha256(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
) -> None:
    host, _api = private_host
    result = runner.invoke(app, ["converge", str(private_checkout / PRIVATE_ROOT)])

    assert result.exit_code == 0, result.output
    assert "Plan: 1 to import, 0 to add, 1 to change, 0 to destroy." in result.output
    assert 'module.repository["homelab"].github_repository_ruleset.main' in result.output
    assert PRIVATE_PLAN_SHA256 in result.output
    assert "--plan-file" in result.output
    assert "--reviewed-sha256" in result.output
    assert host.verbs == ["init", "plan", "show"]


def test_private_root_apply_stops_when_saved_plan_differs_from_reviewed_sha256(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    tmp_path: Path,
) -> None:
    host, api = private_host
    plan_file = tmp_path / "plans" / "dan-petty-private.tfplan"
    plan_file.parent.mkdir(parents=True)
    plan_file.write_bytes(PRIVATE_PLAN_BYTES)

    # Tamper with the saved plan after review
    plan_file.write_bytes(b"tampered-plan-bytes")

    with pytest.raises(TFConvergeError) as caught:
        converge(
            private_checkout / PRIVATE_ROOT,
            backup_dir=tmp_path / "backup",
            plan_file=plan_file,
            reviewed_sha256=PRIVATE_PLAN_SHA256,
        )

    assert caught.value.details["step"] == "review"
    assert PRIVATE_PLAN_SHA256 in str(caught.value)
    assert api.writes == []
    assert host.verbs == []


def test_private_root_second_run_applies_matching_reviewed_plan_and_checks_drift(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    tmp_path: Path,
) -> None:
    host, api = private_host
    plan_file = tmp_path / "plans" / "dan-petty-private.tfplan"
    plan_file.parent.mkdir(parents=True)
    plan_file.write_bytes(PRIVATE_PLAN_BYTES)

    result = runner.invoke(
        app,
        [
            "converge",
            str(private_checkout / PRIVATE_ROOT),
            "--plan-file",
            str(plan_file),
            "--reviewed-sha256",
            f"sha256:{PRIVATE_PLAN_SHA256}",
        ],
    )

    assert result.exit_code == 0, result.output
    assert api.writes == []
    assert host.verbs == ["init", "show", "apply", "plan", "show"]
    apply_call = host.tofu("apply")[0]
    assert str(plan_file.resolve()) in apply_call.argv
    drift_call = host.tofu("plan")[0]
    assert "-refresh-only" in drift_call.argv


def test_private_root_dry_run_prints_requests_and_makes_none(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    github_api: GitHubApiFake,
    private_checkout: Path,
    tmp_path: Path,
) -> None:
    host, api = private_host
    result = runner.invoke(app, ["converge", "--dry-run", str(private_checkout / PRIVATE_ROOT)])

    assert result.exit_code == 0, result.output
    assert github_api.sent == []
    assert api.writes == []
    assert host.verbs == []
    assert "tofu init -no-color" in result.output
    assert "tofu plan -no-color" in result.output
    assert "tofu show -no-color" in result.output
    assert "tofu apply" not in result.output

    plan_file = tmp_path / "reviewed.tfplan"
    plan_file.write_bytes(PRIVATE_PLAN_BYTES)
    result_apply = runner.invoke(
        app,
        [
            "converge",
            "--dry-run",
            str(private_checkout / PRIVATE_ROOT),
            "--plan-file",
            str(plan_file),
            "--reviewed-sha256",
            PRIVATE_PLAN_SHA256,
        ],
    )
    assert result_apply.exit_code == 0, result_apply.output
    assert "tofu apply -no-color" in result_apply.output
    assert "tofu plan -no-color -refresh-only" in result_apply.output


def test_private_root_review_args_reject_incomplete_missing_or_public_root(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    checkout: Path,
    config: Callable[..., Any],
    tmp_path: Path,
) -> None:
    plan_file = tmp_path / "missing.tfplan"
    with pytest.raises(TFConvergeError, match="Pass both --plan-file and --reviewed-sha256"):
        converge(private_checkout / PRIVATE_ROOT, plan_file=plan_file)
    with pytest.raises(TFConvergeError, match="Pass both --plan-file and --reviewed-sha256"):
        converge(private_checkout / PRIVATE_ROOT, reviewed_sha256=PRIVATE_PLAN_SHA256)
    with pytest.raises(TFConvergeError, match="does not exist"):
        converge(
            private_checkout / PRIVATE_ROOT,
            plan_file=plan_file,
            reviewed_sha256=PRIVATE_PLAN_SHA256,
        )

    # A root configured without saved-plan review refuses --plan-file/--reviewed-sha256
    config(
        tf={
            "converge_roots": {"tf/github/dan-petty": "dan-petty/infra"},
            "converge_review_required_roots": [],
        }
    )
    Host(private_host[0].fake, checkout)
    with pytest.raises(TFConvergeError, match="accepts no --plan-file"):
        converge(
            checkout / ROOT,
            plan_file=plan_file,
            reviewed_sha256=PRIVATE_PLAN_SHA256,
        )


def test_default_public_root_targets_homelab_with_saved_plan_review(
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Default converge config maps tf/github/dan-petty to dan-petty/homelab with saved-plan review (ADR 0063)."""
    from devops_cli.tf.converge import preflight_local

    homelab_checkout = tmp_path / "homelab"
    root = homelab_checkout / ROOT
    root.mkdir(parents=True)
    (root / "repositories.yaml").write_text("devops-cli:\n  visibility: public\n")
    h = Host(process_fake, homelab_checkout)
    h.git["origin"] = "https://github.com/dan-petty/homelab.git"

    ctx = preflight_local(root, fetch=False)
    assert ctx.relative_root == ROOT
    assert ctx.owner == "dan-petty"
    assert ctx.requires_plan_review is True


def test_custom_converge_roots_setting_overrides_defaults(
    process_fake: ProcessFake,
    config: Callable[..., Any],
    tmp_path: Path,
) -> None:
    """Custom tf.converge_roots and tf.converge_review_required_roots decouple converge from hardcoded repos (#9121)."""
    from devops_cli.tf.converge import preflight_local

    custom_root_rel = "tf/github/example-org"
    env_checkout = tmp_path / "env"
    root = env_checkout / custom_root_rel
    root.mkdir(parents=True)
    (root / "repositories.yaml").write_text("app:\n  visibility: public\n")
    config(
        tf={
            "converge_roots": {custom_root_rel: "example-org/env"},
            "converge_review_required_roots": [],
        }
    )
    h = Host(process_fake, env_checkout)
    h.git["origin"] = "https://github.com/example-org/env.git"

    ctx = preflight_local(root, fetch=False)
    assert ctx.relative_root == custom_root_rel
    assert ctx.owner == "example-org"
    assert ctx.requires_plan_review is False


# ── the plan list of the saved-plan review (#9739) ────────────────────────────


def _planned_lines(output: str) -> list[str]:
    """The lines of the plan list: `  <labels>: <address>`."""
    return [line.strip() for line in output.splitlines() if re.fullmatch(r"\s+[a-z, ]+: \S+", line)]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            (
                ("github_repository.a", ["no-op"], {"id": "a"}),
                ("github_repository.b", ["no-op"], None),
                ("github_repository.c", ["no-op"], None),
                ("data.github_user.me", ["read"], None),
            ),
            ["import: github_repository.a"],
        ),
        (
            (
                ("github_repository_ruleset.r", ["update"], {"id": "7"}, _removal()),
                ("github_repository.b", ["no-op"], None),
            ),
            ["import, update: github_repository_ruleset.r"],
        ),
    ],
    ids=["no-op-import", "import-and-update"],
)
def test_the_plan_list_labels_only_real_imports(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    private_checkout: Path,
    changes: tuple[Any, ...],
    expected: list[str],
) -> None:
    """The plan list names an import only for a change with `importing`, with the update of the
    same change. It leaves out a `no-op` resource and a data source with no import."""
    host, _api = private_host
    host.plan = _plan_json(*changes)

    result = runner.invoke(app, ["converge", str(private_checkout / PRIVATE_ROOT)])

    assert result.exit_code == 0, result.output
    lines = _planned_lines(result.output)
    assert lines == expected
    counts = parse_plan_counts(host.plan)
    assert sum("import" in line.split(":")[0] for line in lines) == counts.imports == 1


def test_the_plan_list_keeps_the_labels_of_each_action() -> None:
    """Each create, update, destroy and replace keeps its label, and an import comes first. A
    `no-op` or `read` change with no import gets no line (#9739). Each other action, such as the
    `forget` of a `removed` block, gets a line with its own name."""
    counts = parse_plan_counts(
        _plan_json(
            ("a.import", ["no-op"], True),
            ("a.imported_and_changed", ["update"], True),
            ("a.changed", ["update"], False),
            ("a.new", ["create"], False),
            ("a.gone", ["delete"], False),
            ("a.replaced", ["delete", "create"], False),
            ("a.replaced_first", ["create", "delete"], False),
            ("a.forgotten", ["forget"], False),
            ("a.same", ["no-op"], False),
            ("data.a.read", ["read"], False),
        )
    )

    assert planned_change_labels(counts) == [
        ("import", "a.import"),
        ("import, update", "a.imported_and_changed"),
        ("update", "a.changed"),
        ("create", "a.new"),
        ("destroy", "a.gone"),
        ("replace", "a.replaced"),
        ("replace", "a.replaced_first"),
        ("forget", "a.forgotten"),
    ]


# ── the snapshot of the updated rulesets ──────────────────────────────────────

PRIVATE_RULESET = 'module.repository["homelab"].github_repository_ruleset.main'
EXTRA_APPROVAL = "require_extra_approval_for_unattributed_changes"


def _pull_request_rule(**parameters: Any) -> dict[str, Any]:
    """The `pull_request` rule of the GitHub API, with the extra-approval field off."""
    return {
        "type": "pull_request",
        "parameters": {
            "required_approving_review_count": 0,
            EXTRA_APPROVAL: False,
            **parameters,
        },
    }


def _status_checks_rule(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """The `required_status_checks` rule of the GitHub API, with these checks."""
    return {
        "type": "required_status_checks",
        "parameters": {
            "strict_required_status_checks_policy": False,
            "required_status_checks": checks,
        },
    }


def _code_scanning_rule(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """The `code_scanning` rule of the GitHub API, with these tools."""
    return {"type": "code_scanning", "parameters": {"code_scanning_tools": tools}}


def _ruleset_update(before: dict[str, Any], after: dict[str, Any]) -> str:
    """The plan JSON of one update of the ruleset `main` of homelab."""
    change = {"before": before, "after": after, "after_unknown": {"etag": True}}
    return _plan_json((PRIVATE_RULESET, ["update"], False, change))


def _with_rules(fields: dict[str, Any], **rules: Any) -> dict[str, Any]:
    """`fields` with `rules` set in its one rules block."""
    return {**fields, "rules": [{**fields["rules"][0], **rules}]}


def _snapshot_file(tmp_path: Path, repo: str, live: dict[str, Any], when: str) -> Path:
    """The file of the answer of GitHub before or after the apply for the ruleset `live`."""
    return tmp_path / "backup" / f"{repo}-ruleset-{live['name']}-{live['id']}-{when}.json"


def _on_apply(host: Host, change: Callable[[], None]) -> None:
    """Make `tofu apply` run `change` first, as an apply changes the live ruleset."""

    def answer(_call: ProcessCall) -> ProcessAnswer:
        change()
        return ProcessAnswer()

    host.fake.answer(("tofu", "apply"), answer)


@pytest.fixture
def reviewed_run(
    private_host: tuple[Host, RulesetApi], private_checkout: Path, tmp_path: Path
) -> Callable[[], Any]:
    """One run of the second step on `homelab`: it applies the reviewed plan, with the backups
    under `tmp_path`."""
    plan_file = tmp_path / "plans" / "dan-petty-private.tfplan"
    plan_file.parent.mkdir(parents=True)
    plan_file.write_bytes(PRIVATE_PLAN_BYTES)
    return lambda: converge(
        private_checkout / PRIVATE_ROOT,
        backup_dir=tmp_path / "backup",
        plan_file=plan_file,
        reviewed_sha256=PRIVATE_PLAN_SHA256,
    )


def test_ruleset_snapshot_reports_a_field_that_the_plan_does_not_change(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    reviewed_run: Callable[[], Any],
    tmp_path: Path,
) -> None:
    host, api = private_host
    live = api.named("homelab", "main") or {}
    live["rules"] = [OTHER_RULE, _pull_request_rule(), _status_checks_rule([])]

    def turn_on_the_field() -> None:
        live["rules"] = [OTHER_RULE, _pull_request_rule(**{EXTRA_APPROVAL: True})]

    host.plan = _ruleset_update(_ruleset_fields([EMPTY_CHECK]), _ruleset_fields([]))
    _on_apply(host, turn_on_the_field)

    with pytest.raises(TFConvergeError) as caught:
        reviewed_run()

    backup = _snapshot_file(tmp_path, "homelab", live, "before")
    message = str(caught.value)
    assert caught.value.details["step"] == "ruleset"
    assert (
        f"homelab ruleset main: rules.pull_request.parameters.{EXTRA_APPROVAL}: false -> true"
        in message
    )
    assert str(backup) in message
    assert "the plan did not change" in message
    # The plan removes the empty check, so that change is no problem.
    assert "required_status_checks" not in message
    assert host.verbs == ["init", "show", "apply"]


def test_ruleset_snapshot_accepts_a_field_that_the_plan_changes(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    reviewed_run: Callable[[], Any],
    tmp_path: Path,
) -> None:
    host, api = private_host
    live = api.named("homelab", "main") or {}
    live["rules"] = [OTHER_RULE, _pull_request_rule()]
    before = _ruleset_fields([])
    after = _with_rules(before, pull_request=[{"required_approving_review_count": 1}])
    host.plan = _ruleset_update(before, after)
    _on_apply(
        host,
        lambda: live.update(
            rules=[OTHER_RULE, _pull_request_rule(required_approving_review_count=1)]
        ),
    )

    result = reviewed_run()

    assert result.applied
    assert host.verbs == ["init", "show", "apply", "plan", "show"]
    assert _snapshot_file(tmp_path, "homelab", live, "after").is_file()


SCANNING_TOOL = {"tool": "CodeQL", "alerts_threshold": "errors"}


@pytest.mark.parametrize(
    ("plan_rules_before", "plan_rules_after", "live_before", "live_after"),
    [
        pytest.param(
            {"required_status_checks": [EMPTY_CHECK]},
            {"required_status_checks": [REAL_CHECK]},
            [_status_checks_rule([])],
            [_status_checks_rule([{"context": "ci"}])],
            id="required_check",
        ),
        pytest.param(
            {},
            {"required_code_scanning": [{"required_code_scanning_tool": [SCANNING_TOOL]}]},
            [],
            [_code_scanning_rule([SCANNING_TOOL])],
            id="required_code_scanning",
        ),
        pytest.param(
            {"required_code_scanning": [{"required_code_scanning_tool": []}]},
            {"required_code_scanning": [{"required_code_scanning_tool": [SCANNING_TOOL]}]},
            [_code_scanning_rule([])],
            [_code_scanning_rule([SCANNING_TOOL])],
            id="required_code_scanning_tool",
        ),
    ],
)
def test_ruleset_snapshot_maps_the_names_that_differ_between_plan_and_api(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    reviewed_run: Callable[[], Any],
    plan_rules_before: dict[str, Any],
    plan_rules_after: dict[str, Any],
    live_before: list[dict[str, Any]],
    live_after: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    host, api = private_host
    live = api.named("homelab", "main") or {}
    live["rules"] = [OTHER_RULE, *live_before]
    before = _with_rules(_ruleset_fields([]), **plan_rules_before)
    after = _with_rules(_ruleset_fields([]), **plan_rules_after)
    host.plan = _ruleset_update(before, after)
    _on_apply(host, lambda: live.update(rules=[OTHER_RULE, *live_after]))

    result = reviewed_run()

    assert result.applied
    assert _snapshot_file(tmp_path, "homelab", live, "after").is_file()


def test_ruleset_snapshot_ignores_updated_at(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    reviewed_run: Callable[[], Any],
    tmp_path: Path,
) -> None:
    host, api = private_host
    live = api.named("homelab", "main") or {}
    live["updated_at"] = "2026-12-01T00:00:00Z"
    host.plan = _ruleset_update(_ruleset_fields([EMPTY_CHECK]), _ruleset_fields([]))
    _on_apply(host, lambda: live.update(updated_at="2026-12-02T00:00:00Z"))

    result = reviewed_run()

    assert result.applied
    assert _snapshot_file(tmp_path, "homelab", live, "after").is_file()


def test_ruleset_snapshot_writes_the_before_answer_to_the_backup_folder(
    agent_caller: None,
    private_host: tuple[Host, RulesetApi],
    reviewed_run: Callable[[], Any],
    tmp_path: Path,
) -> None:
    host, api = private_host
    live = api.named("homelab", "main") or {}
    live["rules"] = [OTHER_RULE, _pull_request_rule()]
    host.plan = _ruleset_update(_ruleset_fields([EMPTY_CHECK]), _ruleset_fields([]))
    before_file = _snapshot_file(tmp_path, "homelab", live, "before")
    held_at_apply: list[dict[str, Any]] = []
    answer_before = copy.deepcopy(live)

    def read_the_backup() -> None:
        if before_file.is_file():
            held_at_apply.append(json.loads(before_file.read_text(encoding="utf-8")))

    _on_apply(host, read_the_backup)

    reviewed_run()

    assert held_at_apply == [answer_before]
    assert _snapshot_file(tmp_path, "homelab", live, "after").is_file()


def test_ruleset_snapshot_sends_no_get_without_a_ruleset_update(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    counts = parse_plan_counts(
        _plan_json(
            ('module.repository["homelab"].github_repository.this', ["update"], False),
            (PRIVATE_RULESET, ["no-op"], True),
            ('module.repository["homelab"].github_repository_ruleset.new', ["create"], False),
        )
    )

    updates = planned_ruleset_updates(counts)
    snapshots = snapshot_rulesets(get_github_session(), "dan-petty", updates, tmp_path / "backup")

    assert updates == ()
    assert snapshots == ()
    assert github_api.sent == []
    assert not (tmp_path / "backup").exists()


def test_ruleset_snapshot_runs_in_the_plain_path(
    agent_caller: None,
    host: Host,
    rulesets: RulesetApi,
    run: Callable[[], Any],
    tmp_path: Path,
) -> None:
    live = rulesets.named("danielpetty.com", "main") or {}
    live["rules"] = [OTHER_RULE, _pull_request_rule()]
    host.plan = _plan_json((EMPTY_RULE_ADDRESS, ["update"], False, _removal()))
    before_file = _snapshot_file(tmp_path, "danielpetty.com", live, "before")
    seen_at_apply: list[bool] = []

    def turn_on_the_field() -> None:
        seen_at_apply.append(before_file.is_file())
        live["rules"] = [OTHER_RULE, _pull_request_rule(**{EXTRA_APPROVAL: True})]

    _on_apply(host, turn_on_the_field)

    with pytest.raises(TFConvergeError) as caught:
        run()

    assert seen_at_apply == [True]
    assert caught.value.details["step"] == "ruleset"
    assert f"danielpetty.com ruleset main: rules.pull_request.parameters.{EXTRA_APPROVAL}" in str(
        caught.value
    )
    assert host.verbs == ["init", "plan", "show", "apply"]


def _snapshot_gets(requests: list[Any]) -> list[tuple[int, Any]]:
    """The position and request of each ruleset GET that has a condition on `github_repository_ruleset`."""
    return [
        (position, request)
        for position, request in enumerate(requests)
        if request.method == "GET" and "github_repository_ruleset" in request.condition
    ]


def _position(requests: list[Any], target: str) -> int:
    return next(i for i, request in enumerate(requests) if request.target == target)


def test_ruleset_snapshot_is_listed_in_the_dry_run(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    def context(relative_root: str, *, review: bool) -> ConvergeContext:
        return ConvergeContext(
            root=tmp_path / relative_root,
            checkout=tmp_path,
            owner="dan-petty",
            repositories=("homelab",),
            relative_root=relative_root,
            requires_plan_review=review,
        )

    reviewed = plan_converge(
        context(PRIVATE_ROOT, review=True), plan_file=tmp_path / "reviewed.tfplan"
    )
    plain = plan_converge(context(ROOT, review=False))

    for requests in (reviewed, plain):
        found = _snapshot_gets(requests)
        apply_at = _position(requests, "tofu apply")
        assert [(request.target, position < apply_at) for position, request in found] == [
            ("/repos/dan-petty/<repo>/rulesets", True),
            ("/repos/dan-petty/<repo>/rulesets/<ruleset id>", True),
            ("/repos/dan-petty/<repo>/rulesets/<ruleset id>", False),
        ]
        assert all("update" in request.condition for _, request in found)
    assert github_api.sent == []


def test_ruleset_snapshot_names_the_step_in_the_help() -> None:
    result = runner.invoke(app, ["converge", "--help"])

    help_text = " ".join(result.output.replace("│", " ").split())
    assert result.exit_code == 0, result.output
    assert "ruleset snapshot" in help_text
