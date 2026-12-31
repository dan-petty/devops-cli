"""`devops tf converge`: bring an allowed GitHub settings root to its code in one checked run (#8160).

The owner decided on 2026-12-03 that an agent may apply the GitHub settings root after the owner
merges the pull request that changes it: the merge is the approval (ADR 0046). The run keeps the shape of the owner steps of dan-petty/infra#243 and each step is safe
to run twice:

1. Preflight: the root is one of `CONST_TF_CONVERGE_ROOTS`, the checkout holds its repository (an
   origin on `CONST_TF_CONVERGE_HOST` over https or ssh) on branch `main`, `git fetch` worked and
   HEAD is `origin/main`, the tree is clean with no ignored file, the GitHub token is valid, and
   the current kube context reaches the state.
2. The move: each repository of the root whose live ruleset `main` holds `code_quality` or
   `code_coverage` gets a ruleset `quality` with those rules first, and then `main` loses them. The
   provider cannot hold these rules (integrations/terraform-provider-github#3664), so a plan made
   before the move would drop them. The old `main` is saved first, outside the checkout. The move
   stays done when a later step stops, and each rule stays in force at every moment.
3. `tofu init`, `tofu plan -out` of a plan file that this run makes, and a check of the counts of
   the plan: 0 to destroy, 0 replaces, and `create`/`update` changes only for resource types in
   `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`.
4. The ruleset snapshot: before the apply, a GET of each `github_repository_ruleset` that the plan
   updates, saved in the backup folder. After the apply, a GET of each again, and a stop when a field
   changed that the plan did not change (#9822). The provider cannot hold each field of a ruleset
   (integrations/terraform-provider-github#3768), so neither the plan nor the drift check shows
   such a change. The check runs after the apply and cannot prevent the change: the backup file
   holds the old value.
5. `tofu apply` of that saved plan, only after the check passed and the snapshot was saved, and a
   drift check that must find no difference. The ruleset check runs before the drift check.

The REST calls of the move go through the GitHub session of the process, inside this module only.
The guard of `devops gh api` for an agent stays as it is, and `devops tf apply` keeps its refusal.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

import yaml

from devops_cli.config.constants import (
    CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES,
    CONST_TF_CONVERGE_BACKUP_DIR,
    CONST_TF_CONVERGE_BRANCH,
    CONST_TF_CONVERGE_HOST,
    CONST_TF_CONVERGE_MAIN_RULESET,
    CONST_TF_CONVERGE_MOVED_RULES,
    CONST_TF_CONVERGE_PLAN_DIR,
    CONST_TF_CONVERGE_QUALITY_RULESET,
    CONST_TF_CONVERGE_REMOTE,
    CONST_TF_CONVERGE_REVIEW_REQUIRED_ROOTS,
    CONST_TF_CONVERGE_ROOTS,
    CONST_TF_CONVERGE_STATE_NAMESPACE,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import user_data_root
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import DevOpsCLIError, TFConvergeError
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.output import print_info, print_success
from devops_cli.tf.access import tf_interrupt_grace
from devops_cli.tf.env import kube_backend_env
from devops_cli.tf.tf_plans import build_tf_apply_cmd, build_tf_init_cmd, build_tf_plan_cmd

if TYPE_CHECKING:
    from devops_cli.github.session import GitHubSession

# The file of the root that names its repositories, one key for each.
_REPOSITORIES_FILE: Final[str] = "repositories.yaml"
# The `owner/name` of a remote URL on the one allowed host, over https or ssh:
# `https://github.com/owner/name.git`, `ssh://git@github.com/owner/name` and `git@github.com:owner/name`.
# Any other host, scheme or local path gives no match, so a clone of other code cannot pass.
_HOST: Final[str] = re.escape(CONST_TF_CONVERGE_HOST)
_ORIGIN: Final = re.compile(
    rf"^(?:https://(?:[^@/\s]+@)?{_HOST}/|ssh://(?:[^@/\s]+@)?{_HOST}/|[\w.-]+@{_HOST}:)"
    r"([\w.-]+/[\w.-]+?)(?:\.git)?/?$"
)
# The user and the password of a URL, which an error message must not print.
_USERINFO: Final = re.compile(r"//[^@/\s]*@")
_BINARY: Final[str] = "tofu"
_NO_PROMPT: Final[tuple[str, ...]] = ("-input=false",)
# The plan actions that change no resource and no state, so the plan list prints no line for them.
_UNCHANGED_ACTIONS: Final[frozenset[str]] = frozenset({"no-op", "read"})
_RULESET_TYPE: Final[str] = "github_repository_ruleset"
# The ruleset field that GitHub writes on each write, so the compare of the two answers skips it.
_RULESET_SNAPSHOT_SKIP: Final[frozenset[str]] = frozenset({"updated_at"})
# The names of the API that the plan writes in another form, in API-name to plan-name form: a rule
# type, and a parameter of a rule. A plain name match would stop the run on an approved change.
_PLAN_RULE_NAMES: Final[Mapping[str, str]] = MappingProxyType(
    {"code_scanning": "required_code_scanning"}
)
_PLAN_PARAMETER_NAMES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "required_status_checks": "required_check",
        "code_scanning_tools": "required_code_scanning_tool",
    }
)
# The module key of the address of a resource: `module.repository["<repo>"].<type>.<name>`.
_MODULE_REPOSITORY: Final = re.compile(r'module\.repository\["([^"]+)"\]')
# What a value of a compare is when its ruleset holds no such field, and how the error shows it.
_ABSENT: Final = object()
_ABSENT_TEXT: Final[str] = "absent"


@dataclass(frozen=True)
class PlanCounts:
    """What a saved plan does, counted from `tofu show -json`: the same numbers as the line
    `Plan: N to import, A to add, C to change, D to destroy.`"""

    imports: int = 0
    add: int = 0
    change: int = 0
    destroy: int = 0
    added: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    destroyed: tuple[str, ...] = ()
    # The address of each change with `importing`, in plan order: `imports` counts them.
    imported: tuple[str, ...] = ()
    # The before and after of each change, by address, for the check of what changes.
    details: Mapping[str, PlannedChange] = field(default_factory=dict, compare=False)
    # The Terraform resource type of each resource change, by address.
    types: Mapping[str, str] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class PlannedChange:
    """The `before`, `after`, `after_unknown` and `actions` of one resource change of a plan."""

    before: Any = None
    after: Any = None
    after_unknown: Any = None
    # The `change.actions` of the plan JSON, such as `("delete", "create")` or `("forget",)`.
    actions: tuple[str, ...] = ()


@dataclass(frozen=True)
class CheckedPlan:
    """A saved plan of this run whose counts passed `require_allowed_counts`. Only `check_plan`
    makes one, and `apply_checked_plan` is the only apply of the command."""

    file: Path
    counts: PlanCounts


@dataclass(frozen=True)
class RepoMove:
    """What the move did for one repository: `moved` lists the rule types now in `quality`."""

    repo: str
    moved: tuple[str, ...] = ()
    skipped: str = ""
    backup: Path | None = None


@dataclass(frozen=True)
class RulesetUpdate:
    """One `github_repository_ruleset` that a saved plan updates: its repository, the name and the
    target that GitHub holds before the apply, the plan address and the planned change."""

    repo: str
    name: str
    target: str
    address: str
    change: PlannedChange


@dataclass(frozen=True)
class RulesetSnapshot:
    """The answer of GitHub for one updated ruleset before the apply, and the file that holds it."""

    repo: str
    name: str
    ruleset_id: int
    update: RulesetUpdate
    body: Mapping[str, Any]
    path: Path


@dataclass(frozen=True)
class ConvergeContext:
    """The checked inputs of a run."""

    root: Path
    checkout: Path
    owner: str
    repositories: tuple[str, ...]
    env: Mapping[str, str] = field(default_factory=dict)
    relative_root: str = ""
    requires_plan_review: bool = False


@dataclass(frozen=True)
class ConvergeResult:
    """What a run did."""

    moves: tuple[RepoMove, ...]
    counts: PlanCounts
    plan_file: Path | None = None
    plan_sha256: str = ""
    applied: bool = True


# =============================================================================
# Counts of a plan
# =============================================================================


def parse_plan_counts(payload: str | Mapping[str, Any]) -> PlanCounts:
    """Count the imports, adds, changes and destroys of the plan JSON of `tofu show -json`.

    A replace holds the actions delete and create, so it counts as one add and one destroy. An
    import with no change holds the action `no-op` and counts only as an import. Text that is not
    a plan stops the run: no count is better than a guessed one. A plan holds the key
    `format_version` and one of `resource_changes` and `planned_values`, so `{}` and any other
    object of no plan is refused, not counted as zero.
    """
    try:
        data = json.loads(payload) if isinstance(payload, str) else dict(payload)
    except (TypeError, ValueError) as exc:
        raise TFConvergeError(
            ERRORS.tf.converge_step_failed.format(
                step="show", code=0, detail=f"the saved plan is no JSON ({exc})"
            ),
            step="show",
        ) from exc
    if not isinstance(data, dict):
        raise TFConvergeError(
            ERRORS.tf.converge_step_failed.format(
                step="show", code=0, detail="the saved plan is no JSON object"
            ),
            step="show",
        )
    if "format_version" not in data or not ({"resource_changes", "planned_values"} & data.keys()):
        raise TFConvergeError(
            ERRORS.tf.converge_step_failed.format(
                step="show",
                code=0,
                detail="the saved plan holds no format_version and no resource_changes or planned_values",
            ),
            step="show",
        )
    details: dict[str, PlannedChange] = {}
    types: dict[str, str] = {}
    imported: list[str] = []
    added: list[str] = []
    changed: list[str] = []
    destroyed: list[str] = []
    for item in data.get("resource_changes") or []:
        change = item.get("change") or {}
        actions = change.get("actions") or []
        address = str(item.get("address", ""))
        if change.get("importing"):
            imported.append(address)
        details[address] = PlannedChange(
            before=change.get("before"),
            after=change.get("after"),
            after_unknown=change.get("after_unknown"),
            actions=tuple(str(action) for action in actions),
        )
        types[address] = _resource_type(address, item.get("type"))
        if "create" in actions:
            added.append(address)
        if "update" in actions:
            changed.append(address)
        if "delete" in actions:
            destroyed.append(address)
    return PlanCounts(
        imports=len(imported),
        add=len(added),
        change=len(changed),
        destroy=len(destroyed),
        added=tuple(added),
        changed=tuple(changed),
        destroyed=tuple(destroyed),
        imported=tuple(imported),
        details=details,
        types=types,
    )


def _resource_type(address: str, raw_type: Any = None) -> str:
    """Return the Terraform resource type from `raw_type` or fallback to parsing `address`."""
    if isinstance(raw_type, str) and raw_type:
        return raw_type
    tail = address.rsplit("]", 1)[-1].lstrip(".")
    parts = tail.split(".")
    return parts[-2] if len(parts) >= 2 else address


def refused_resources(counts: PlanCounts, allowed: Iterable[str] | None = None) -> list[str]:
    """The resources of a plan that the rule does not allow: every delete, every replace, and each
    create or update whose resource type is not in `allowed`. An import with no change stays allowed."""
    permitted = set(CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES if allowed is None else allowed)
    destroyed = set(counts.destroyed)

    def _is_allowed(address: str) -> bool:
        return counts.types.get(address) in permitted or _resource_type(address) in permitted

    return [
        *(
            f"add {address}"
            for address in counts.added
            if not _is_allowed(address) or address in destroyed
        ),
        *(f"destroy {address}" for address in counts.destroyed),
        *(f"change {address}" for address in counts.changed if not _is_allowed(address)),
    ]


def require_allowed_counts(counts: PlanCounts, allowed: Iterable[str] | None = None) -> None:
    """Stop with a clear message on any count that the rule does not allow."""
    permitted = CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES if allowed is None else allowed
    refused = refused_resources(counts, permitted)
    if not refused:
        return
    raise TFConvergeError(
        ERRORS.tf.converge_counts_refused.format(
            add=counts.add,
            change=counts.change,
            destroy=counts.destroy,
            allowed=", ".join(sorted(permitted)) or "none",
            refused=", ".join(refused),
        ),
        step="counts",
    )


# =============================================================================
# The move of the rules to the ruleset quality
# =============================================================================


def moved_rules(ruleset: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The rules of a ruleset that the provider cannot hold, in their order."""
    return [
        dict(rule)
        for rule in ruleset.get("rules") or []
        if rule.get("type") in CONST_TF_CONVERGE_MOVED_RULES
    ]


def quality_body(main: Mapping[str, Any], rules: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The request body that creates `quality`: the branch condition of `main`, enforcement
    `active`, no bypass actor, and the moved rules."""
    return {
        "name": CONST_TF_CONVERGE_QUALITY_RULESET,
        "target": main.get("target"),
        "enforcement": "active",
        "bypass_actors": [],
        "conditions": main.get("conditions"),
        "rules": [dict(rule) for rule in rules],
    }


def main_body(main: Mapping[str, Any]) -> dict[str, Any]:
    """The request body that writes `main` back with every field as it is, minus the moved
    rules."""
    return {
        "name": main.get("name"),
        "target": main.get("target"),
        "enforcement": main.get("enforcement"),
        "bypass_actors": main.get("bypass_actors") or [],
        "conditions": main.get("conditions"),
        "rules": [
            rule
            for rule in main.get("rules") or []
            if rule.get("type") not in CONST_TF_CONVERGE_MOVED_RULES
        ],
    }


def _parameters(rule: Mapping[str, Any]) -> Any:
    return rule.get("parameters") or {}


def quality_problems(
    quality: Mapping[str, Any], main: Mapping[str, Any], rules: Sequence[Mapping[str, Any]]
) -> list[str]:
    """What an existing `quality` lacks to take over `rules` from `main` with no gap: each rule type
    that it does not hold with the same parameters, enforcement other than `active`, branch
    conditions other than those of `main`, and any bypass actor. Empty means it is safe to remove
    the rules from `main`."""
    held = {rule.get("type"): _parameters(rule) for rule in quality.get("rules") or []}
    problems = [
        str(rule["type"])
        for rule in rules
        if rule["type"] not in held or held[rule["type"]] != _parameters(rule)
    ]
    if quality.get("enforcement") != "active":
        problems.append(f"enforcement {quality.get('enforcement')} (needs active)")
    if quality.get("conditions") != main.get("conditions"):
        problems.append("conditions that differ from main")
    if quality.get("bypass_actors"):
        problems.append("a bypass actor")
    return problems


def _named(rulesets: Iterable[Mapping[str, Any]], name: str) -> Mapping[str, Any] | None:
    return next(
        (r for r in rulesets if r.get("name") == name and r.get("target") == "branch"), None
    )


def move_rules(session: GitHubSession, owner: str, repo: str, backup_dir: Path) -> RepoMove:
    """Move `code_quality` and `code_coverage` of the ruleset `main` of one repository to the
    ruleset `quality`.

    A repository whose `main` holds neither rule is skipped, so a second run changes nothing. The
    old `main` goes to `backup_dir` before the first write. `quality` is created first and `main`
    is written second, so no rule is ever missing from both. An existing `quality` that does not
    hold each moved rule with the same parameters, in force, on the branches of `main` and with no
    bypass actor, stops the run before any write: removing the rules from `main` would leave the
    branch with less protection than before.
    """
    base = f"/repos/{owner}/{repo}/rulesets"
    listing = list(session.paginate(base))
    summary = _named(listing, CONST_TF_CONVERGE_MAIN_RULESET)
    if summary is None:
        return RepoMove(repo, skipped="no ruleset main")
    main = session.rest("GET", f"{base}/{summary['id']}")
    rules = moved_rules(main)
    if not rules:
        return RepoMove(repo, skipped="ruleset main holds neither code_quality nor code_coverage")
    types = tuple(str(rule["type"]) for rule in rules)
    existing = _named(listing, CONST_TF_CONVERGE_QUALITY_RULESET)
    if existing is not None:
        problems = quality_problems(session.rest("GET", f"{base}/{existing['id']}"), main, rules)
        if problems:
            raise TFConvergeError(
                ERRORS.tf.converge_quality_incomplete.format(
                    ruleset=CONST_TF_CONVERGE_QUALITY_RULESET, repo=repo, rules=", ".join(problems)
                ),
                step="move",
            )
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{repo}-main-{summary['id']}.json"
    backup.write_text(json.dumps(main, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    created = existing is None
    if created:
        session.rest("POST", base, body=quality_body(main, rules))
    session.rest("PUT", f"{base}/{summary['id']}", body=main_body(main))
    left = moved_rules(session.rest("GET", f"{base}/{summary['id']}"))
    if left:
        raise TFConvergeError(
            ERRORS.tf.converge_move_unverified.format(
                main=CONST_TF_CONVERGE_MAIN_RULESET,
                repo=repo,
                rules=", ".join(str(rule["type"]) for rule in left),
                backup=backup,
            ),
            step="move",
        )
    return RepoMove(repo, moved=types, backup=backup)


# =============================================================================
# The snapshot of the updated rulesets
# =============================================================================


def _plan_text(plans: Sequence[Any], key: str) -> str:
    """The first non-empty text that `key` holds in `plans`, or an empty text."""
    for plan in plans:
        value = plan.get(key) if isinstance(plan, Mapping) else None
        if isinstance(value, str) and value:
            return value
    return ""


def _ruleset_update(address: str, change: PlannedChange) -> RulesetUpdate:
    """The repository, the name and the target of an updated ruleset. The repository comes from the
    plan, or else from the module key of the address. A guessed repository would read the wrong
    ruleset, so a plan that names none of them stops the run before the apply."""
    repo = _plan_text((change.after, change.before), "repository")
    if not repo and (found := _MODULE_REPOSITORY.search(address)):
        repo = found.group(1)
    name = _plan_text((change.before, change.after), "name")
    target = _plan_text((change.before, change.after), "target")
    for field_name, value in (("repository", repo), ("name", name), ("target", target)):
        if not value:
            raise TFConvergeError(
                ERRORS.tf.converge_ruleset_unnamed.format(address=address, field=field_name),
                step="ruleset",
            )
    return RulesetUpdate(repo=repo, name=name, target=target, address=address, change=change)


def planned_ruleset_updates(counts: PlanCounts) -> tuple[RulesetUpdate, ...]:
    """Each `github_repository_ruleset` with an `update` action in the plan, in plan order. A
    create has no state before the apply, and a replace holds a delete, which `refused_resources`
    refuses before any apply."""
    return tuple(
        _ruleset_update(address, change)
        for address, change in counts.details.items()
        if (counts.types.get(address) or _resource_type(address)) == _RULESET_TYPE
        and "update" in change.actions
    )


def _write_json(path: Path, body: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _file_part(text: str) -> str:
    """`text` as one part of a file name: a character outside letters, digits, `.`, `_` and `-`
    becomes `_`, so a ruleset name cannot leave the backup folder."""
    return re.sub(r"[^\w.-]", "_", text)


def snapshot_rulesets(
    session: GitHubSession, owner: str, updates: Iterable[RulesetUpdate], folder: Path
) -> tuple[RulesetSnapshot, ...]:
    """GET each updated ruleset before the apply and save the answer in `folder`.

    The listing of a repository is read once, and the ruleset is found in it by its name and its
    target, as `move_rules` finds `main`. A ruleset that the listing does not hold is left out. A
    plan with no update makes no request and writes no file.
    """
    listings: dict[str, list[Mapping[str, Any]]] = {}
    snapshots: list[RulesetSnapshot] = []
    for update in updates:
        base = f"/repos/{owner}/{update.repo}/rulesets"
        if update.repo not in listings:
            listings[update.repo] = list(session.paginate(base))
        summary = next(
            (
                r
                for r in listings[update.repo]
                if r.get("name") == update.name and r.get("target") == update.target
            ),
            None,
        )
        if summary is None:
            continue
        body = session.rest("GET", f"{base}/{summary['id']}")
        path = folder / (
            f"{_file_part(update.repo)}-ruleset-{_file_part(update.name)}-{summary['id']}-before.json"
        )
        _write_json(path, body)
        snapshots.append(
            RulesetSnapshot(
                repo=update.repo,
                name=update.name,
                ruleset_id=int(summary["id"]),
                update=update,
                body=body,
                path=path,
            )
        )
    return tuple(snapshots)


def _rules_by_type(ruleset: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {str(rule.get("type")): rule for rule in ruleset.get("rules") or []}


def ruleset_differences(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> list[tuple[str, Any, Any]]:
    """The `(path, before, after)` of each value that differs between two answers of GitHub for one
    ruleset, in name order. A value is one top-level field, or one `parameters` entry of a rule,
    keyed by the rule `type`: a list or a mapping is not split further. A rule that one side
    lacks is one value. `updated_at` is skipped, because GitHub writes it on each write. A value
    that one side lacks is `_ABSENT`."""
    found: list[tuple[str, Any, Any]] = []
    for key in sorted((before.keys() | after.keys()) - _RULESET_SNAPSHOT_SKIP - {"rules"}):
        was, now = before.get(key, _ABSENT), after.get(key, _ABSENT)
        if was != now:
            found.append((key, was, now))
    was_rules, now_rules = _rules_by_type(before), _rules_by_type(after)
    for rule_type in sorted(was_rules.keys() | now_rules.keys()):
        was_rule, now_rule = was_rules.get(rule_type), now_rules.get(rule_type)
        if was_rule is None or now_rule is None:
            found.append(
                (
                    f"rules.{rule_type}",
                    _ABSENT if was_rule is None else was_rule,
                    _ABSENT if now_rule is None else now_rule,
                )
            )
            continue
        was_params, now_params = was_rule.get("parameters") or {}, now_rule.get("parameters") or {}
        for param in sorted(was_params.keys() | now_params.keys()):
            was, now = was_params.get(param, _ABSENT), now_params.get(param, _ABSENT)
            if was != now:
                found.append((f"rules.{rule_type}.parameters.{param}", was, now))
    return found


def _plan_rule(plan: Any, plan_type: str) -> Any:
    """The value of the rule `plan_type` in the one `rules` block of a plan side."""
    blocks = plan.get("rules") if isinstance(plan, Mapping) else None
    first = blocks[0] if isinstance(blocks, list) and blocks else None
    return first.get(plan_type) if isinstance(first, Mapping) else None


def _plan_parameter(plan: Any, plan_type: str, plan_param: str) -> Any:
    """The value of one parameter of a rule in a plan side. The plan holds each rule type as a list
    of one block."""
    block = _plan_rule(plan, plan_type)
    if isinstance(block, list):
        block = block[0] if block else None
    return block.get(plan_param) if isinstance(block, Mapping) else None


def _plan_reader(path: str) -> Callable[[Any], Any] | None:
    """The reader of one side of the plan at the place of an API path, or `None` for a path of
    another form than a top-level field, `rules.<type>` and `rules.<type>.parameters.<param>`. The
    names of the alias tables turn the API names into the plan names."""
    parts = path.split(".")
    if len(parts) == 1:
        return lambda plan: _plan_value(plan, path)
    if parts[0] != "rules":
        return None
    plan_type = _PLAN_RULE_NAMES.get(parts[1], parts[1])
    if len(parts) == 2:
        return lambda plan: _plan_rule(plan, plan_type)
    if len(parts) == 4 and parts[2] == "parameters":
        plan_param = _PLAN_PARAMETER_NAMES.get(parts[3], parts[3])
        return lambda plan: _plan_parameter(plan, plan_type, plan_param)
    return None


def _plan_changes_path(change: PlannedChange, path: str) -> bool:
    """Whether the plan `before` and `after` differ at the place of an API path. A path that the
    plan has no place for is no change of the plan, so the run reports it."""
    read = _plan_reader(path)
    return read is not None and bool(read(change.before) != read(change.after))


def _plan_value(plan: Any, key: str) -> Any:
    return plan.get(key) if isinstance(plan, Mapping) else None


def _after_file(before_file: Path) -> Path:
    """The file of the answer after the apply, beside the file of the answer before it."""
    return before_file.with_name(before_file.name.removesuffix("-before.json") + "-after.json")


def _field_text(value: Any) -> str:
    return _ABSENT_TEXT if value is _ABSENT else json.dumps(value, sort_keys=True)


def check_ruleset_snapshots(
    session: GitHubSession, owner: str, snapshots: Iterable[RulesetSnapshot]
) -> None:
    """GET each snapshotted ruleset after the apply, save the answer beside the first one and stop
    when a field changed that the plan did not change. One error lists each such field of each
    ruleset, so the next one needs no second run. The apply is done: the check cannot prevent the
    change, and the file of the answer before it holds the old value."""
    problems: list[str] = []
    for snapshot in snapshots:
        after = session.rest(
            "GET", f"/repos/{owner}/{snapshot.repo}/rulesets/{snapshot.ruleset_id}"
        )
        _write_json(_after_file(snapshot.path), after)
        problems.extend(
            MESSAGES.tf.converge_ruleset_field.format(
                repo=snapshot.repo,
                name=snapshot.name,
                path=path,
                before=_field_text(was),
                after=_field_text(now),
                backup=snapshot.path,
            )
            for path, was, now in ruleset_differences(snapshot.body, after)
            if not _plan_changes_path(snapshot.update.change, path)
        )
    if problems:
        raise TFConvergeError(
            ERRORS.tf.converge_ruleset_changed.format(
                count=len(problems), fields="; ".join(problems)
            ),
            step="ruleset",
        )


# =============================================================================
# Preflight
# =============================================================================


def _git(checkout: Path, *args: str, local: bool = True) -> str:
    result = run_subprocess(["git", *args], cwd=checkout, local_read=local, quiet=True)
    return result.stdout.strip() if result.returncode == 0 else ""


def _git_raw(checkout: Path, *args: str, local: bool = True) -> str:
    result = run_subprocess(["git", *args], cwd=checkout, local_read=local, quiet=True)
    return result.stdout if result.returncode == 0 else ""


def _converge_roots() -> Mapping[str, str]:
    """Configured root-to-repository map for `devops tf converge`, falling back to defaults."""
    configured = load_settings().tf.converge_roots
    return CONST_TF_CONVERGE_ROOTS if configured is None else configured


def _converge_review_required_roots() -> frozenset[str]:
    """Configured roots requiring two-run saved-plan SHA-256 review, falling back to defaults."""
    configured = load_settings().tf.converge_review_required_roots
    if configured is None:
        return CONST_TF_CONVERGE_REVIEW_REQUIRED_ROOTS
    return frozenset(configured)


def allowed_root(root: Path) -> tuple[str, Path]:
    """The path of `root` inside its checkout, and the checkout, when `root` is an allowed root.

    The path is one of the configured converge roots (`tf.converge_roots`, defaulting to
    `CONST_TF_CONVERGE_ROOTS`), so `./tf/github/dan-petty` and an absolute path of the same folder
    both pass, and a folder of another name does not.
    """
    roots = _converge_roots()
    allowed = ", ".join(sorted(roots))
    top = _git(root, "rev-parse", "--show-toplevel")
    if not top:
        raise TFConvergeError(
            ERRORS.tf.converge_root_refused.format(root=root, allowed=allowed), step="preflight"
        )
    checkout = Path(top).resolve()
    try:
        relative = root.resolve().relative_to(checkout).as_posix()
    except ValueError:
        relative = ""
    if relative not in roots:
        raise TFConvergeError(
            ERRORS.tf.converge_root_refused.format(root=root, allowed=allowed), step="preflight"
        )
    return relative, checkout


def _dirty_paths(checkout: Path, relative: str) -> list[str]:
    """The porcelain lines that make the tree not clean. A change and an untracked file count at
    any place in the checkout. An ignored file counts only in the folder of the root, because
    OpenTofu reads `terraform.tfvars` and `*.auto.tfvars` there, which the `.gitignore` of the
    repository ignores. The folder `.terraform` of `tofu init` is not listed."""
    fields = _git_raw(
        checkout, "status", "--porcelain", "-z", "--untracked-files=all", "--ignored"
    ).split("\0")
    prefix = f"{relative}/"
    kept: list[str] = []
    index = 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            index += 1
        if status == "!!":
            if not (path == relative or path.startswith(prefix)):
                continue
            if ".terraform" in Path(path).parts:
                continue
        kept.append(entry)
    return kept


def require_checkout(checkout: Path, relative: str, *, fetch: bool) -> None:
    """Stop unless the checkout is the repository of the root, on branch `main`, at the HEAD of
    `origin/main`, with a clean tree."""
    expected = _converge_roots()[relative]
    url = _git(checkout, "remote", "get-url", CONST_TF_CONVERGE_REMOTE)
    found = _ORIGIN.search(url)
    if found is None or found.group(1).casefold() != expected.casefold():
        raise TFConvergeError(
            ERRORS.tf.converge_origin_refused.format(
                root=relative,
                origin=_USERINFO.sub("//", url) or "none",
                expected=f"{expected} on {CONST_TF_CONVERGE_HOST}",
            ),
            step="preflight",
        )
    remote_ref = f"{CONST_TF_CONVERGE_REMOTE}/{CONST_TF_CONVERGE_BRANCH}"
    if fetch:
        fetched = run_subprocess(
            ["git", "fetch", "--quiet", CONST_TF_CONVERGE_REMOTE, CONST_TF_CONVERGE_BRANCH],
            cwd=checkout,
            quiet=True,
        )
        if fetched.returncode != 0:
            raise TFConvergeError(
                ERRORS.tf.converge_checkout_refused.format(
                    branch=CONST_TF_CONVERGE_BRANCH,
                    remote=CONST_TF_CONVERGE_REMOTE,
                    reason=f"git fetch failed, so {remote_ref} may be old: "
                    + (fetched.stderr or "no output").strip()[-200:],
                    remedy="",
                ),
                step="preflight",
            )
    reason = ""
    remedy = ""
    if _git(checkout, "rev-parse", "--abbrev-ref", "HEAD") != CONST_TF_CONVERGE_BRANCH:
        reason = f"the checkout is not on branch {CONST_TF_CONVERGE_BRANCH}"
    elif (head := _git(checkout, "rev-parse", "HEAD")) != _git(checkout, "rev-parse", remote_ref):
        reason = f"HEAD {head[:12] or 'unknown'} is not {remote_ref}"
    elif dirty := _dirty_paths(checkout, relative):
        paths = [line[3:] for line in dirty]
        reason = f"the tree holds changes, untracked or ignored files ({', '.join(paths[:3])})"
        if any(line.startswith("!! ") for line in dirty):
            remedy = " Move the file, or use a new clone."
    if reason:
        raise TFConvergeError(
            ERRORS.tf.converge_checkout_refused.format(
                branch=CONST_TF_CONVERGE_BRANCH,
                remote=CONST_TF_CONVERGE_REMOTE,
                reason=reason,
                remedy=remedy,
            ),
            step="preflight",
        )


def require_token(session: GitHubSession) -> None:
    """Stop unless GitHub accepts the token of the session. `GET /rate_limit` costs no quota and
    works for a user token and for an App installation token."""
    try:
        session.rest("GET", "/rate_limit")
    except DevOpsCLIError as exc:
        raise TFConvergeError(
            ERRORS.tf.converge_token_refused.format(reason=exc.message), step="preflight"
        ) from exc


def kube_env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """The settings of the Kubernetes backend (`kube_backend_env`). Stops when the namespace of
    the state is not reachable with them."""
    env = kube_backend_env(environ)
    config = env.get("KUBE_CONFIG_PATH")
    context = env.get("KUBE_CTX")
    namespace = CONST_TF_CONVERGE_STATE_NAMESPACE
    argv = ["kubectl", *(["--kubeconfig", config] if config else [])]
    reach = (
        run_subprocess([*argv, "--context", context, "get", "namespace", namespace], quiet=True)
        if context
        else None
    )
    if reach is None or reach.returncode != 0:
        detail = (reach.stderr if reach else "no current kube context").strip()
        raise TFConvergeError(
            ERRORS.tf.converge_kube_refused.format(namespace=namespace, reason=detail),
            step="preflight",
        )
    return env


def repositories_of(root: Path) -> tuple[str, ...]:
    """The repositories of the root: the keys of its `repositories.yaml`."""
    data = yaml.safe_load((root / _REPOSITORIES_FILE).read_text(encoding="utf-8")) or {}
    return tuple(str(name) for name in data)


def preflight_local(root: Path, *, fetch: bool) -> ConvergeContext:
    """The checks that read no service but git: the allowed root, its repository, branch, HEAD and
    tree."""
    relative, checkout = allowed_root(root)
    require_checkout(checkout, relative, fetch=fetch)
    owner = _converge_roots()[relative].split("/", 1)[0]
    return ConvergeContext(
        root=checkout / relative,
        checkout=checkout,
        owner=owner,
        repositories=repositories_of(root),
        relative_root=relative,
        requires_plan_review=relative in _converge_review_required_roots(),
    )


# =============================================================================
# The run
# =============================================================================


_ANSI_ESCAPE: Final[re.Pattern[str]] = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_FRAME: Final[re.Pattern[str]] = re.compile(r"^│\s?")


def _diagnostic_detail(output: str) -> list[str]:
    """The lines of the detail of a failed OpenTofu step: each line that is not blank, from the
    first `Error:` line to the end of the output, with no ANSI escape sequence and no frame. The
    output holds no `Error:` line when the step fails before OpenTofu writes a diagnostic, and
    then the detail is the last five lines."""
    lines = [_FRAME.sub("", line).strip() for line in _ANSI_ESCAPE.sub("", output).splitlines()]
    first = next((n for n, line in enumerate(lines) if line.startswith("Error:")), None)
    if first is None:
        return [line for line in lines if line][-5:]
    return [line for line in lines[first:] if line]


def _no_color(argv: Sequence[str]) -> tuple[str, ...]:
    """The command with `-no-color` directly after the subcommand, where OpenTofu takes it."""
    return (argv[0], argv[1], "-no-color", *argv[2:])


def _tofu(
    context: ConvergeContext, step: str, argv: Sequence[str], *, capture: bool = False
) -> str:
    """Run one OpenTofu command in the root, with the token and the kube settings, with no color,
    and stop on a failed exit code."""
    argv = _no_color(argv)
    result = run_subprocess(
        argv,
        cwd=context.root,
        env=dict(context.env),
        capture_output=True,
        check=False,
        interrupt_grace=tf_interrupt_grace(argv[1:]),
    )
    if result.returncode != 0:
        detail = _diagnostic_detail(result.stderr or result.stdout or "")
        raise TFConvergeError(
            ERRORS.tf.converge_step_failed.format(
                step=step, code=result.returncode, detail=" | ".join(detail)
            ),
            step=step,
        )
    return result.stdout if capture else ""


def check_plan(
    context: ConvergeContext, plan_file: Path, *, announce_apply: bool = True
) -> CheckedPlan:
    """Plan into `plan_file`, count the plan and stop on a count that is not allowed. The command
    makes the file in this run, so the plan that the apply reads is never an old one."""
    plan_file.parent.mkdir(parents=True, exist_ok=True)
    _tofu(context, "plan", build_tf_plan_cmd(_BINARY, out=plan_file, extra_args=_NO_PROMPT))
    counts = _show_and_check_counts(context, plan_file)
    if announce_apply:
        print_info(MESSAGES.tf.converge_counts_ok, prefix=False)
    return CheckedPlan(file=plan_file, counts=counts)


def _show_and_check_counts(context: ConvergeContext, plan_file: Path) -> PlanCounts:
    """Read `tofu show -json`, print the plan summary, and enforce allowed counts."""
    shown = _tofu(context, "show", [_BINARY, "show", "-json", str(plan_file)], capture=True)
    counts = parse_plan_counts(shown)
    print_info(
        MESSAGES.tf.converge_counts.format(
            imports=counts.imports, add=counts.add, change=counts.change, destroy=counts.destroy
        ),
        prefix=False,
    )
    require_allowed_counts(counts)
    return counts


def _action_labels(actions: Sequence[str]) -> list[str]:
    """The plan-list labels of the `change.actions` of one change. A delete and a create together
    are `replace`, and a delete alone is `destroy`. `no-op` and `read` change nothing and get no
    label. Each other action keeps its own name, such as `forget` of a `removed` block."""
    shown = [action for action in actions if action not in _UNCHANGED_ACTIONS]
    if set(shown) == {"delete", "create"}:
        return ["replace"]
    return ["destroy" if action == "delete" else action for action in shown]


def planned_change_labels(counts: PlanCounts) -> list[tuple[str, str]]:
    """The `(labels, address)` of each resource change and import of a plan, in plan order. A change
    with `importing` is labelled `import`, also with its create or update (`import, update`). A
    `no-op` or `read` change with no import gets no line (#9739). Each other action gets a label,
    so the review sees each change of the state."""
    imported = set(counts.imported)
    lines: list[tuple[str, str]] = []
    for address, change in counts.details.items():
        labels = (["import"] if address in imported else []) + _action_labels(change.actions)
        if labels:
            lines.append((", ".join(labels), address))
    return lines


def _print_planned_changes(counts: PlanCounts) -> None:
    """Print each resource change and import of a checked plan for second-agent review."""
    for labels, address in planned_change_labels(counts):
        print_info(
            MESSAGES.tf.converge_plan_change.format(action=labels, address=address), prefix=False
        )


def plan_folder() -> Path:
    """Folder under the user data root where saved plans live outside every checkout."""
    return user_data_root() / CONST_TF_CONVERGE_PLAN_DIR


def saved_plan_path(relative_root: str, plan_dir: Path | None = None) -> Path:
    """Return the saved `.tfplan` path for `relative_root` outside the checkout."""
    return (plan_dir or plan_folder()) / f"{relative_root.replace('/', '-')}.tfplan"


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_reviewed_plan(
    context: ConvergeContext,
    plan_file: Path | None,
    reviewed_sha256: str | None,
    *,
    check_file: bool = True,
) -> tuple[Path | None, str]:
    """Validate `--plan-file` and `--reviewed-sha256` against the root policy and file digest."""
    if plan_file is None and reviewed_sha256 is None:
        return None, ""
    if not context.requires_plan_review:
        raise TFConvergeError(
            ERRORS.tf.converge_plan_review_unsupported.format(root=context.relative_root),
            step="review",
        )
    if plan_file is None or reviewed_sha256 is None:
        raise TFConvergeError(ERRORS.tf.converge_plan_review_args, step="review")
    expected = reviewed_sha256.removeprefix("sha256:").strip().lower()
    if not check_file:
        return plan_file, expected
    if not plan_file.is_file():
        raise TFConvergeError(
            ERRORS.tf.converge_plan_file_missing.format(plan_file=plan_file), step="review"
        )
    actual = _file_sha256(plan_file)
    if actual != expected:
        raise TFConvergeError(
            ERRORS.tf.converge_plan_sha_mismatch.format(
                plan_file=plan_file, actual=actual, expected=expected
            ),
            step="review",
        )
    return plan_file, actual


def apply_checked_plan(context: ConvergeContext, plan: CheckedPlan) -> None:
    """Apply the saved plan whose counts passed. This is the only apply of the command."""
    _tofu(context, "apply", build_tf_apply_cmd(_BINARY, plan_file=plan.file))


def _with_attributes(address: str, attributes: list[str]) -> str:
    """`address`, with the names of its changed attributes when the plan gives them."""
    return f"{address} ({', '.join(attributes)})" if attributes else address


def require_no_drift(context: ConvergeContext) -> None:
    """Stop unless the refresh plan after the apply finds no drift and no failed check. The rule is
    that of `devops tf drift` (`drift_exit_code`). An ignored `resource_drift` entry and the exit
    code 2 of `tofu plan` alone are no drift (#9748)."""
    from devops_cli.tf.analysis import drift_exit_code, read_plan_drift

    result = read_plan_drift(context.root, binary=_BINARY, env=dict(context.env))
    for item in result.ignored:
        print_info(
            MESSAGES.tf.converge_drift_ignored.format(address=item.address, reason=item.reason),
            prefix=False,
        )
    if not drift_exit_code(result):
        return
    problems = [
        *(["plan error: " + result.plan_error] if result.plan_error else []),
        *(
            _with_attributes(address, result.changed_attributes.get(address, []))
            for address in result.drifted
        ),
        *(f"output {name}" for name in result.output_changes),
        *result.failed_checks,
        *result.unknown_checks,
    ]
    raise TFConvergeError(
        ERRORS.tf.converge_drift_remains.format(detail=", ".join(problems) or "unknown"),
        step="drift",
    )


def backup_folder() -> Path:
    """The folder of the saved rulesets: under the user data root, never in a checkout. A folder
    in the checkout of dan-petty/infra, which does not ignore `.data`, would make the tree dirty
    and refuse the next run."""
    return user_data_root() / CONST_TF_CONVERGE_BACKUP_DIR


def _apply_with_ruleset_check(
    context: ConvergeContext, plan: CheckedPlan, session: GitHubSession, folder: Path
) -> None:
    """Apply the checked plan between the two ruleset reads. Before the apply, the run saves each
    ruleset that the plan updates. After it, the run stops when a field of such a ruleset changed
    that the plan did not change (#9822)."""
    snapshots = snapshot_rulesets(
        session, context.owner, planned_ruleset_updates(plan.counts), folder
    )
    apply_checked_plan(context, plan)
    check_ruleset_snapshots(session, context.owner, snapshots)


def _apply_reviewed_plan(
    context: ConvergeContext,
    verified_plan: Path,
    actual_sha: str,
    session: GitHubSession,
    folder: Path,
) -> ConvergeResult:
    """Init, re-verify counts, apply `verified_plan` with the ruleset snapshot, and confirm zero
    remaining drift."""
    _tofu(context, "init", build_tf_init_cmd(_BINARY, extra_args=_NO_PROMPT))
    counts = _show_and_check_counts(context, verified_plan)
    print_info(MESSAGES.tf.converge_counts_ok, prefix=False)
    _apply_with_ruleset_check(
        context, CheckedPlan(file=verified_plan, counts=counts), session, folder
    )
    require_no_drift(context)
    print_success(MESSAGES.tf.converge_done.format(root=context.root))
    return ConvergeResult(
        moves=(), counts=counts, plan_file=verified_plan, plan_sha256=actual_sha, applied=True
    )


def converge(
    directory: Path,
    *,
    session_factory: Callable[[], GitHubSession] | None = None,
    backup_dir: Path | None = None,
    plan_dir: Path | None = None,
    plan_file: Path | None = None,
    reviewed_sha256: str | None = None,
) -> ConvergeResult:
    """Run every step in order on `directory`, which must be an allowed root, and return what it
    did. Any step that fails stops the run, and the apply never starts before the counts check."""
    context = preflight_local(directory, fetch=True)
    verified_plan, actual_sha = verify_reviewed_plan(context, plan_file, reviewed_sha256)
    if session_factory is None:
        from devops_cli.github.session import get_github_session

        session_factory = get_github_session
    session = session_factory()
    require_token(session)
    env = {**kube_env(), "GITHUB_TOKEN": session.token}
    context = ConvergeContext(
        root=context.root,
        checkout=context.checkout,
        owner=context.owner,
        repositories=context.repositories,
        env=env,
        relative_root=context.relative_root,
        requires_plan_review=context.requires_plan_review,
    )
    print_info(MESSAGES.tf.converge_header.format(root=context.root), prefix=False)
    folder = backup_dir or backup_folder()
    if verified_plan is not None:
        return _apply_reviewed_plan(context, verified_plan, actual_sha, session, folder)
    moves = tuple(
        _report(move_rules(session, context.owner, repo, folder)) for repo in context.repositories
    )
    _tofu(context, "init", build_tf_init_cmd(_BINARY, extra_args=_NO_PROMPT))
    if context.requires_plan_review:
        out_plan = saved_plan_path(context.relative_root, plan_dir)
        plan = check_plan(context, out_plan, announce_apply=False)
        digest = _file_sha256(out_plan)
        _print_planned_changes(plan.counts)
        print_info(
            MESSAGES.tf.converge_counts_pending_review.format(root=context.relative_root),
            prefix=False,
        )
        print_info(
            MESSAGES.tf.converge_plan_saved.format(
                plan_file=out_plan, sha256=digest, root=context.relative_root
            ),
            prefix=False,
        )
        return ConvergeResult(
            moves=moves, counts=plan.counts, plan_file=out_plan, plan_sha256=digest, applied=False
        )
    with tempfile.TemporaryDirectory(prefix="converge-") as scratch:
        plan = check_plan(context, Path(scratch) / "converge.tfplan")
        _apply_with_ruleset_check(context, plan, session, folder)
    require_no_drift(context)
    print_success(MESSAGES.tf.converge_done.format(root=context.root))
    return ConvergeResult(moves=moves, counts=plan.counts)


def _report(move: RepoMove) -> RepoMove:
    """Print what the move did for one repository, and give the move back."""
    if move.skipped:
        print_info(
            MESSAGES.tf.converge_move_skip.format(repo=move.repo, reason=move.skipped), prefix=False
        )
        return move
    print_info(
        MESSAGES.tf.converge_move_found.format(
            repo=move.repo, ruleset=CONST_TF_CONVERGE_MAIN_RULESET, rules=", ".join(move.moved)
        ),
        prefix=False,
    )
    print_info(
        MESSAGES.tf.converge_move_done.format(repo=move.repo, backup=move.backup), prefix=False
    )
    return move


# =============================================================================
# Dry run
# =============================================================================


def _ruleset_snapshot_requests(
    base: str, where: str
) -> tuple[list[PlannedRequest], PlannedRequest]:
    """The GETs of the ruleset snapshot: the listing and the read by ID before the apply, and the
    read by ID after it. The dry run reads no plan, so each condition names the planned updates of
    `where`, and the ID of a ruleset is a placeholder."""
    before = [
        PlannedRequest(
            "GET",
            base,
            condition=f"for each repository of {where} that updates a {_RULESET_TYPE}",
        ),
        PlannedRequest(
            "GET",
            f"{base}/<ruleset id>",
            condition=f"for each {_RULESET_TYPE} with an update action in {where}",
        ),
    ]
    after = PlannedRequest(
        "GET",
        f"{base}/<ruleset id>",
        condition=(
            f"after the apply, for each {_RULESET_TYPE} with an update action in {where} "
            "that the snapshot step read"
        ),
    )
    return before, after


def plan_converge(
    context: ConvergeContext, *, plan_file: Path | None = None
) -> list[PlannedRequest]:
    """The requests of a run, in order, with no value that a read gives. A dry run prints these
    and makes none of them."""
    base = f"/repos/{context.owner}/<repo>/rulesets"
    preflight_requests = [
        PlannedRequest(
            "EXEC",
            "git fetch",
            ("git", "fetch", "--quiet", CONST_TF_CONVERGE_REMOTE, CONST_TF_CONVERGE_BRANCH),
        ),
        PlannedRequest("GET", "/rate_limit"),
        PlannedRequest(
            "EXEC",
            "kubectl get namespace",
            (
                "kubectl",
                "--kubeconfig",
                "<default kubeconfig>",
                "--context",
                "<current context>",
                "get",
                "namespace",
                CONST_TF_CONVERGE_STATE_NAMESPACE,
            ),
        ),
    ]
    init_request = PlannedRequest(
        "EXEC",
        "tofu init",
        _no_color(build_tf_init_cmd(_BINARY, extra_args=_NO_PROMPT)),
    )
    if plan_file is not None:
        snapshot_before, snapshot_after = _ruleset_snapshot_requests(base, "the saved plan")
        return [
            *preflight_requests,
            init_request,
            PlannedRequest(
                "EXEC", "tofu show", _no_color((_BINARY, "show", "-json", str(plan_file)))
            ),
            *snapshot_before,
            PlannedRequest(
                "EXEC",
                "tofu apply",
                _no_color((_BINARY, "apply", str(plan_file))),
                condition="the saved plan SHA-256 matches --reviewed-sha256 and counts pass",
            ),
            snapshot_after,
            PlannedRequest(
                "EXEC",
                "tofu plan -refresh-only",
                _no_color((_BINARY, "plan", "-refresh-only", "-detailed-exitcode", "-lock=false")),
            ),
        ]
    move_requests = [
        PlannedRequest(
            "GET",
            base,
            condition="for each repository: " + ", ".join(context.repositories),
        ),
        PlannedRequest("GET", f"{base}/<main id>"),
        PlannedRequest(
            "POST",
            base,
            stdin='{"name": "quality", "enforcement": "active", "bypass_actors": [], "rules": <moved rules of main>}',
            condition="main holds code_quality or code_coverage and quality does not exist",
        ),
        PlannedRequest(
            "PUT",
            f"{base}/<main id>",
            stdin='{"name": "main", "rules": <rules of main without the moved rules>}',
            condition="main holds code_quality or code_coverage; the old main is saved first",
        ),
    ]
    plan_target = (
        str(saved_plan_path(context.relative_root))
        if context.requires_plan_review
        else "<plan file of this run>"
    )
    plan_and_show = [
        init_request,
        PlannedRequest(
            "EXEC",
            "tofu plan",
            _no_color(build_tf_plan_cmd(_BINARY, out=plan_target, extra_args=_NO_PROMPT)),
        ),
        PlannedRequest("EXEC", "tofu show", _no_color((_BINARY, "show", "-json", plan_target))),
    ]
    if context.requires_plan_review:
        return [*preflight_requests, *move_requests, *plan_and_show]
    snapshot_before, snapshot_after = _ruleset_snapshot_requests(base, "the plan")
    return [
        *preflight_requests,
        *move_requests,
        *plan_and_show,
        *snapshot_before,
        PlannedRequest(
            "EXEC",
            "tofu apply",
            _no_color((_BINARY, "apply", plan_target)),
            condition="the plan holds 0 to add, 0 to destroy, and no change outside the allowed list",
        ),
        snapshot_after,
        PlannedRequest(
            "EXEC",
            "tofu plan -refresh-only",
            _no_color((_BINARY, "plan", "-refresh-only", "-detailed-exitcode", "-lock=false")),
        ),
    ]
