"""Rows 0 to 6 and 10: the preflight, the repository, its settings, its release environment and
its ruleset.

Each row reads the live value with GET, compares it with the baseline as a subset
(`model.differences`), and gives each difference to the writer. GitHub leaves a field out of its
reply to a token that may not read it, so rows 2 and 10 compare only the keys that the reply holds
(`model.held_differences`): a key that the reply does not hold is unknown, and with no other
difference the row is `not readable` (#6875). A private repository on the Free plan answers 403
for its rulesets: it gets no release flow and no ruleset (D2), and the preflight adds the person
step.
"""

from __future__ import annotations

import copy
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import partial
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import quote

from devops_cli.config.constants import (
    CONST_GITHUB_USER_AGENT,
    CONST_TF_CONVERGE_MAIN_RULESET,
    CONST_TF_CONVERGE_MOVED_RULES,
    CONST_TF_CONVERGE_QUALITY_RULESET,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.github.onboard.baseline import read_repository_settings
from devops_cli.github.onboard.model import (
    DOC_AGENT_STEPS,
    DOC_ENVIRONMENTS,
    DOC_GET_REPOSITORY,
    DOC_GET_RULESET,
    DOC_RULESETS,
    DOC_SCOPES,
    DOC_SECRETS,
    DOC_VARIABLES,
    AgentStep,
    PersonStep,
    Row,
    RowContext,
    RowState,
    change_lines,
    differences,
    held_differences,
)
from devops_cli.github.onboard.ruleset_merge import merge_live_ruleset
from devops_cli.github.onboard.template_pr import (
    LEAF_REASON,
    drop_empty_check_rules,
    unreported_checks,
)
from devops_cli.tf.converge import quality_problems

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.github.onboard.baseline import Baseline
    from devops_cli.github.onboard.routes import RouteWriter
    from devops_cli.github.session import GitHubSession

_SCOPES_HEADER: Final[str] = "x-oauth-scopes"
_NEEDED_SCOPES: Final[tuple[str, ...]] = ("repo", "workflow")
# No key of the Service App goes into a repository (#6771).
_SERVICE_APP_PREFIX: Final[str] = "SERVICE_APP_"
# The roadmap jobs read the issues of each repository, so the command turns them on.
_ROADMAP_REPOSITORY: Final[dict[str, Any]] = {"has_issues": True}
_CODE_QUALITY_STATE: Final[dict[str, str]] = {"state": "configured"}
_CODE_QUALITY_RULE: Final[str] = "code_quality"
_NO_CODE_QUALITY_REASON: Final[str] = (
    "GitHub answers 404: the plan of the account has no Code Quality"
)
_CODE_SCANNING_RULE: Final[str] = "code_scanning"
_NO_CODE_SCANNING_REASON: Final[str] = "not available on this plan: GitHub answers 403 or 404"
# A rule type of the baseline that needs a feature that some plans do not have: the probe suffix
# under the repository, the HTTP statuses that mean the feature is absent, and the reason (#10423,
# #10827).
_RULE_FEATURES: Final[tuple[tuple[str, str, frozenset[int], str], ...]] = (
    (
        _CODE_QUALITY_RULE,
        "code-quality/setup",
        frozenset({HTTPStatus.NOT_FOUND}),
        _NO_CODE_QUALITY_REASON,
    ),
    (
        _CODE_SCANNING_RULE,
        "code-scanning/default-setup",
        frozenset({HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND}),
        _NO_CODE_SCANNING_REASON,
    ),
)
# The setting that gives the value of each variable that the baseline names.
_VARIABLE_SETTINGS: Final[dict[str, str]] = {
    "RELEASE_APP_CLIENT_ID": "github.release_app_client_id"
}
# The secret of the release key, whose value `--release-key-file` or its credential gives.
_RELEASE_KEY_SECRET: Final[str] = "RELEASE_APP_PRIVATE_KEY"  # noqa: S105  # secret name, not a credential
_RELEASE_KEY_CREDENTIAL: Final[str] = "github.release_app_private_key"
# The environment of the release flow and its secret. The OpenTofu module `github-repository` of
# dan-petty/infra creates the environment and no secret, so a baseline with no `environments`
# names neither, and row 6 takes both from here (#10340).
_RELEASE_ENVIRONMENT: Final[dict[str, Any]] = {
    "name": "release",
    "secrets": [_RELEASE_KEY_SECRET],
}
# The protection that the module gives the environment: custom branch policies, and one policy, the
# branch main. GitHub creates an environment with no protection when a workflow first names it, and
# each branch can then deploy to it, so row 6 seals the key only into a protected environment.
_CUSTOM_BRANCH_POLICIES: Final[dict[str, bool]] = {
    "protected_branches": False,
    "custom_branch_policies": True,
}
_MAIN_BRANCH_POLICIES: Final[list[tuple[str, str]]] = [("main", "branch")]
_NO_RELEASE_FLOW_REASON: Final[str] = "the baseline has no release flow"
_OPENTOFU_REASON: Final[str] = (
    "the baseline holds no environment: the OpenTofu module of dan-petty/infra owns it"
)
# A PEM key is a few KiB; a larger file is no key.
_KEY_FILE_MAX_BYTES: Final[int] = 64 * 1024
_RELEASE_CLIENT_ID_VARIABLE: Final[str] = "RELEASE_APP_CLIENT_ID"
_RELEASE_FINGERPRINT_VARIABLE: Final[str] = "RELEASE_APP_KEY_FINGERPRINT"
_REQUIRED_CHECKS_RULE: Final[str] = "required_status_checks"
# A matrix leg reports `<job> (<values>)`, such as `Tests & Coverage (shard 1 of 5)`. The values
# vary by job, so only the shape of the name holds (#7318).
_LEG_PATTERN: Final[re.Pattern[str]] = re.compile(r"(?P<base>.+) \((?P<suffix>.+)\)")
_D2_REASON: Final[str] = (
    "a private repository on the GitHub Free plan has no rulesets and no environments (D2)"
)
# The fields that GitHub gives only to a token with a write permission: "To view merge-related
# settings, you must have the contents:read and contents:write permissions" (REST docs, Get a
# repository), and "the bypass_actors property is only returned if the user making the API request
# has write access to the ruleset" (REST docs, Get a repository ruleset).
_MERGE_SETTINGS_STEP: Final[str] = (
    "GitHub gives the merge settings only to a token with Contents write. Read row 2 with such a "
    "token, such as your own login: `devops repos onboard {repo} --plan --only 2`."
)
_BYPASS_ACTORS_STEP: Final[str] = (
    "GitHub gives the bypass actors of a ruleset only to a token with write access to the ruleset "
    "(Administration write for an App). Read row 10 with such a token, such as your own login: "
    "`devops repos onboard {repo} --plan --only 10`."
)
D2_STEP: Final[PersonStep] = PersonStep(
    "This private repository gets no release flow on the Free plan (D2). To give it one, make it "
    "public or move the account to a paid plan, then run the command again.",
    DOC_ENVIRONMENTS,
)


def _status(exc: DevOpsCLIError) -> int | None:
    """The HTTP status of a failed request, when GitHub answered."""
    status = exc.details.get("status")
    return int(status) if isinstance(status, int) else None


def token_scopes(session: GitHubSession) -> frozenset[str] | None:
    """The OAuth scopes of the token of the session, from `X-OAuth-Scopes` of `GET /user`, or None
    when the token reports none, as a fine-grained token does. An installation token of the App
    has no OAuth scopes, and GitHub refuses it `GET /user`, so the App sends no request (#6783)."""
    from devops_cli.http.egress import EgressLevel
    from devops_cli.http.entry import http_client

    if session.identity.renews:
        return None
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {session.token}",
        "User-Agent": CONST_GITHUB_USER_AGENT,
    }
    with http_client(EgressLevel.PUBLIC) as client:
        response = client.get(f"{CONST_URL_GITHUB_API_BASE}/user", headers=headers)
    if response.status_code != HTTPStatus.OK:
        raise DevOpsCLIError(f"GitHub answered GET /user with HTTP {response.status_code}.")
    if _SCOPES_HEADER not in response.headers:
        return None
    return frozenset(
        scope.strip() for scope in response.headers[_SCOPES_HEADER].split(",") if scope.strip()
    )


def probe_rulesets(session: GitHubSession, ctx: RowContext) -> str | None:
    """Read the rulesets of the repository for rows 0 and 10. A 403 on a private repository marks
    the limit of the Free plan (D2). Gives the reason of a failed probe, else None."""
    try:
        ctx.rulesets = list(session.paginate(f"/repos/{ctx.repo}/rulesets"))
    except DevOpsCLIError as exc:
        if _status(exc) == HTTPStatus.FORBIDDEN and ctx.private:
            ctx.plan_limited = True
            return None
        return f"the rulesets cannot be read: {exc.message}"
    return None


def _secret_names(session: GitHubSession, repo: str) -> list[str]:
    """The names of the Actions secrets of the repository."""
    return [
        str(item.get("name", ""))
        for item in session.paginate(f"/repos/{repo}/actions/secrets", iterable_key="secrets")
    ]


def _baseline_names(baseline: Baseline | None) -> list[str]:
    """Each variable and secret name of the environments of the baseline."""
    if baseline is None:
        return []
    names: list[str] = []
    for environment in baseline.settings.get("environments") or []:
        names.extend(environment.get("variables") or [])
        names.extend(environment.get("secrets") or [])
    return names


def preflight_row(
    session: GitHubSession,
    ctx: RowContext,
    baseline: Baseline | None,
    *,
    scopes: frozenset[str] | None,
    probe: str | None,
) -> Row:
    """Row 0: the scopes of the token, the probe of the rulesets, and no `SERVICE_APP_*` name."""
    problems: list[str] = []
    steps: list[PersonStep] = []
    notes: list[str] = []
    if scopes is None:
        notes.append("the token reports no OAuth scopes")
    else:
        missing = [scope for scope in _NEEDED_SCOPES if scope not in scopes]
        if missing:
            problems.append(f"the token lacks the scopes {', '.join(missing)}")
            steps.append(PersonStep(f"Run `gh auth refresh -s {','.join(missing)}`.", DOC_SCOPES))
    if probe:
        problems.append(probe)
    if ctx.plan_limited:
        notes.append(_D2_REASON)
        steps.append(D2_STEP)
    names = _baseline_names(baseline)
    if ctx.repo_payload is not None:
        names.extend(_secret_names(session, ctx.repo))
    service_names = sorted({name for name in names if name.startswith(_SERVICE_APP_PREFIX)})
    if service_names:
        problems.append(
            f"no key of the Service App goes into a repository (#6771): {', '.join(service_names)}"
        )
    if problems:
        return Row(0, "Preflight", RowState.FAILED, reason="; ".join(problems), steps=tuple(steps))
    return Row(
        0, "Preflight", RowState.PRESENT, reason="; ".join(notes) or None, steps=tuple(steps)
    )


def read_repository(session: GitHubSession, ctx: RowContext) -> None:
    """Read the repository into the context: None when GitHub has no repository of the name."""
    try:
        ctx.repo_payload = session.rest("GET", f"/repos/{ctx.repo}")
    except GitHubNotFoundError:
        ctx.repo_payload = None


def create_row(session: GitHubSession, writer: RouteWriter, ctx: RowContext) -> Row:
    """Row 1: the repository exists, or `--create` makes it with `POST /user/repos` or
    `POST /orgs/{org}/repos` (#6377)."""
    options = ctx.options
    if ctx.repo_payload is not None:
        return Row(1, "Create", RowState.PRESENT)
    if not options.create or options.visibility is None:
        return Row(
            1,
            "Create",
            RowState.FAILED,
            reason="GitHub has no repository of this name",
            changes=("Run with --create --visibility public|private.",),
        )
    login = session.login
    body = {
        "name": options.repo.name,
        "private": options.visibility == "private",
        "auto_init": True,
        "license_template": "mit",
    }
    if login.casefold() != options.repo.owner.casefold():
        answer = writer.rest(
            "create-org-repository", f"/orgs/{quote(options.repo.owner, safe='')}/repos", body
        )
    else:
        answer = writer.rest("create-repository", "/user/repos", body)
    if isinstance(answer, dict):
        ctx.repo_payload = answer
    state = RowState.APPLIED if writer.confirm else RowState.PENDING
    return Row(1, "Create", state, changes=(f"{options.visibility} repository {ctx.repo}",))


def _available_settings(
    desired: dict[str, Any], live: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """`desired` without the security features that the live answer does not hold, which the
    plan of the repository does not have, and their names."""
    wanted = dict(desired.get("security_and_analysis") or {})
    if not wanted:
        return desired, []
    held = live.get("security_and_analysis") or {}
    kept = {key: value for key, value in wanted.items() if key in held}
    left_out = sorted(set(wanted) - set(kept))
    result = {key: value for key, value in desired.items() if key != "security_and_analysis"}
    if kept:
        result["security_and_analysis"] = kept
    return result, left_out


def _unknown(keys: Sequence[str], step: PersonStep) -> tuple[str | None, tuple[PersonStep, ...]]:
    """The reason and the person step of a row whose reply does not hold `keys`, or none."""
    if not keys:
        return None, ()
    return (
        f"the reply of GitHub does not hold these keys, so they are unknown: {', '.join(keys)}",
        (step,),
    )


def _write_state(writer: RouteWriter) -> RowState:
    """The state of a row that wrote, or would write, a difference."""
    return RowState.APPLIED if writer.confirm else RowState.PENDING


# GitHub needs the title of a commit with its message: "Required when using
# squash_merge_commit_message" (REST docs, Update a repository).
_TITLE_OF_MESSAGE: Final[tuple[tuple[str, str], ...]] = (
    ("squash_merge_commit_message", "squash_merge_commit_title"),
    ("merge_commit_message", "merge_commit_title"),
)


def repository_row(writer: RouteWriter, ctx: RowContext, baseline: Baseline) -> Row:
    """Row 2: the `repository` body of the baseline and `has_issues`, in one PATCH. A key that the
    reply does not hold, such as a merge setting for a token without Contents write, is unknown:
    with no other difference the row is `not readable` (#6875)."""
    live = ctx.repo_payload or {}
    desired = {**(baseline.settings.get("repository") or {}), **_ROADMAP_REPOSITORY}
    desired, left_out = _available_settings(desired, live)
    diff, unread = held_differences(desired, live)
    unknown, steps = _unknown(
        unread, PersonStep(_MERGE_SETTINGS_STEP.format(repo=ctx.repo), DOC_GET_REPOSITORY)
    )
    notes = [f"not available on this plan: {', '.join(left_out)}"] if left_out else []
    if unknown:
        notes.append(unknown)
    reason = "; ".join(notes) or None
    if diff is None:
        state = RowState.NOT_READABLE if unread else RowState.PRESENT
        return Row(2, "Repository", state, reason=reason, steps=steps)
    for message, title in _TITLE_OF_MESSAGE:
        if message in diff and title in desired:
            diff.setdefault(title, desired[title])
    writer.rest("repository", f"/repos/{ctx.repo}", diff)
    return Row(
        2,
        "Repository",
        _write_state(writer),
        changes=tuple(change_lines(diff)),
        reason=reason,
        steps=steps,
    )


def _enabled(session: GitHubSession, path: str, *, empty_answer: bool) -> bool | None:
    """Whether a feature is on: a 204 (`empty_answer`) or `enabled: true`, off on 404 when
    `empty_answer` is true, and None when `empty_answer` is false and GitHub answers 403 or 404."""
    try:
        answer = session.rest("GET", path)
    except GitHubNotFoundError:
        return False if empty_answer else None
    except DevOpsCLIError as exc:
        if not empty_answer and _status(exc) == HTTPStatus.FORBIDDEN:
            return None
        raise
    if empty_answer:
        return True
    return bool(isinstance(answer, dict) and answer.get("enabled"))


# The toggles of row 3: the baseline key, the path under the repository, whether GitHub answers a
# GET with 204 and no body, and the routes that turn the feature on and off.
_TOGGLES: Final[tuple[tuple[str, str, bool, str, str], ...]] = (
    (
        "vulnerability_alerts",
        "vulnerability-alerts",
        True,
        "vulnerability-alerts-on",
        "vulnerability-alerts-off",
    ),
    (
        "private_vulnerability_reporting",
        "private-vulnerability-reporting",
        False,
        "private-reporting-on",
        "private-reporting-off",
    ),
    (
        "immutable_releases",
        "immutable-releases",
        False,
        "immutable-releases-on",
        "immutable-releases-off",
    ),
)


def _settings_endpoint(
    session: GitHubSession,
    writer: RouteWriter,
    path: str,
    key: str,
    desired: dict[str, Any],
    route: str,
) -> tuple[list[str], bool]:
    """Compare one settings endpoint with `desired` and write it on a difference. Gives the
    changes, and whether the plan of the repository has no such endpoint (403 or 404)."""
    try:
        live = session.rest("GET", path)
    except DevOpsCLIError as exc:
        if _status(exc) in {HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND}:
            return [], True
        raise
    diff = differences(desired, live)
    if diff is None:
        return [], False
    writer.rest(route, path, desired)
    return change_lines(diff, f"{key}."), False


def security_row(
    session: GitHubSession, writer: RouteWriter, ctx: RowContext, baseline: Baseline
) -> Row:
    """Row 3: the vulnerability alerts, the private reporting, the immutable releases, the
    CodeQL default setup and the permissions of the job token."""
    settings = baseline.settings
    base = f"/repos/{ctx.repo}"
    changes: list[str] = []
    unavailable: list[str] = []
    for key, suffix, empty_answer, on, off in _TOGGLES:
        if key not in settings:
            continue
        wanted = bool(settings[key])
        live = _enabled(session, f"{base}/{suffix}", empty_answer=empty_answer)
        if live is None:
            unavailable.append(key)
        elif live != wanted:
            writer.rest(on if wanted else off, f"{base}/{suffix}")
            changes.append(f"{key}: {str(wanted).lower()}")
    for key, suffix, route in (
        ("code_scanning_default_setup", "code-scanning/default-setup", "code-scanning"),
        ("actions_workflow_permissions", "actions/permissions/workflow", "workflow-permissions"),
    ):
        if not settings.get(key):
            continue
        found, missing = _settings_endpoint(
            session, writer, f"{base}/{suffix}", key, settings[key], route
        )
        changes.extend(found)
        if missing:
            unavailable.append(key)
    reason = f"not available on this plan: {', '.join(unavailable)}" if unavailable else None
    if not changes:
        return Row(3, "Security", RowState.PRESENT, reason=reason)
    return Row(3, "Security", _write_state(writer), changes=tuple(changes), reason=reason)


def code_quality_row(session: GitHubSession, writer: RouteWriter, ctx: RowContext) -> Row:
    """Row 4: Code Quality, which GitHub gives only on a Team or Enterprise plan."""
    path = f"/repos/{ctx.repo}/code-quality/setup"
    live = _read_or_none(session, path)
    if live is None:
        return Row(4, "Code Quality", RowState.NOT_AVAILABLE, reason=_NO_CODE_QUALITY_REASON)
    if differences(_CODE_QUALITY_STATE, live) is None:
        return Row(4, "Code Quality", RowState.PRESENT)
    writer.rest("code-quality", path, dict(_CODE_QUALITY_STATE))
    return Row(4, "Code Quality", _write_state(writer), changes=("state: configured",))


def _environments(baseline: Baseline) -> list[dict[str, Any]]:
    """The environments that the baseline holds: none at a ref after
    dan-petty/github-workflows#229."""
    return list(baseline.settings.get("environments") or [])


def _no_release_flow(number: int, name: str, ctx: RowContext, baseline: Baseline) -> Row | None:
    """The row of a repository with no release flow, else None."""
    if ctx.plan_limited:
        return Row(number, name, RowState.SKIPPED, reason=_D2_REASON)
    if not (_environments(baseline) or baseline.release_flow):
        return Row(number, name, RowState.SKIPPED, reason=_NO_RELEASE_FLOW_REASON)
    return None


def _environment_path(repo: str, name: str) -> str:
    return f"/repos/{repo}/environments/{quote(name, safe='')}"


def _read_or_none(session: GitHubSession, path: str) -> Any:
    """The answer of a GET, or None on 404."""
    try:
        return session.rest("GET", path)
    except GitHubNotFoundError:
        return None


def _branch_policy_changes(
    session: GitHubSession,
    writer: RouteWriter,
    base: str,
    environment: dict[str, Any],
    exists: bool,
) -> list[str]:
    """Write each deployment branch policy of `environment` that GitHub lacks."""
    live = (
        list(session.paginate(f"{base}/deployment-branch-policies", iterable_key="branch_policies"))
        if exists
        else []
    )
    changes: list[str] = []
    for policy in environment.get("branch_policies") or []:
        wanted = {"name": policy["name"], "type": policy.get("type", "branch")}
        if not any(differences(wanted, item) is None for item in live):
            writer.rest("branch-policy", f"{base}/deployment-branch-policies", wanted)
            changes.append(f"branch policy {wanted['name']}")
    return changes


def _variable_changes(
    session: GitHubSession,
    writer: RouteWriter,
    base: str,
    environment: dict[str, Any],
    settings: Settings,
    *,
    exists: bool,
) -> tuple[list[str], list[PersonStep], list[str]]:
    """Write each variable of `environment` whose value differs from its setting."""
    from devops_cli.config.settings import dotted_get

    changes: list[str] = []
    steps: list[PersonStep] = []
    sources: list[str] = []
    template = settings.github.template_repository
    env_name = environment["name"]
    for variable in environment.get("variables") or []:
        setting = _VARIABLE_SETTINGS.get(variable)
        value = dotted_get(settings, setting) if setting else None
        if not value and setting and template:
            fallback = _read_or_none(
                session, f"/repos/{template}/environments/{env_name}/variables/{variable}"
            )
            if fallback is not None and fallback.get("value"):
                value = str(fallback["value"])
                sources.append(f"{variable} from {template}")
        if not value:
            command = f"devops config set {setting} <value>" if setting else "a setting"
            steps.append(
                PersonStep(
                    f"Give the variable {variable} its value: {command}.",
                    DOC_VARIABLES,
                    once_only=setting is not None,
                )
            )
            continue
        live = _read_or_none(session, f"{base}/variables/{variable}") if exists else None
        body = {"name": variable, "value": str(value)}
        if live is None:
            writer.rest("variable-create", f"{base}/variables", body)
            changes.append(f"variable {variable}: created")
        elif live.get("value") != str(value):
            writer.rest("variable-update", f"{base}/variables/{variable}", body)
            changes.append(f"variable {variable}: new value")
    return changes, steps, sources


def environment_row(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    settings: Settings,
) -> Row:
    """Row 5: each environment of the release flow, its branch policies and its variables."""
    skipped = _no_release_flow(5, "Environment", ctx, baseline)
    if skipped is not None:
        return skipped
    if not _environments(baseline):
        return Row(5, "Environment", RowState.SKIPPED, reason=_OPENTOFU_REASON)
    changes: list[str] = []
    steps: list[PersonStep] = []
    sources: list[str] = []
    for environment in _environments(baseline):
        base = _environment_path(ctx.repo, environment["name"])
        try:
            live = _read_or_none(session, base)
        except DevOpsCLIError as exc:
            if _status(exc) != HTTPStatus.FORBIDDEN:
                raise
            step = PersonStep(
                f"GitHub refuses the environment {environment['name']}: {exc.message}",
                DOC_ENVIRONMENTS,
            )
            return Row(5, "Environment", RowState.PERSON, reason=_D2_REASON, steps=(step,))
        wanted = {"deployment_branch_policy": environment.get("deployment_branch_policy")}
        if live is None or differences(wanted, live) is not None:
            writer.rest("environment", base, wanted)
            changes.append(f"environment {environment['name']}")
        changes.extend(_branch_policy_changes(session, writer, base, environment, live is not None))
        found, needed, source_notes = _variable_changes(
            session, writer, base, environment, settings, exists=live is not None
        )
        changes.extend(found)
        steps.extend(needed)
        sources.extend(source_notes)
    reason = "; ".join(sources) if sources else None
    if changes:
        return Row(
            5,
            "Environment",
            _write_state(writer),
            changes=tuple(changes),
            reason=reason,
            steps=tuple(steps),
        )
    state = RowState.PERSON if steps else RowState.PRESENT
    return Row(5, "Environment", state, reason=reason, steps=tuple(steps))


def _read_key_file(path: Any) -> str:
    """The text of the key file, refused when it is too large to be a key. The error names the
    path only."""
    size = path.stat().st_size
    if size > _KEY_FILE_MAX_BYTES:
        raise DevOpsCLIError(f"{path} is {size} bytes, too large to be a private key.")
    return str(path.read_text(encoding="utf-8"))


def _secret_value(secret: str, ctx: RowContext, settings: Settings) -> str | None:
    """The value of `secret`: the key file, else the credential of the release key. The baseline
    names no other secret."""
    from devops_cli.config.settings import get_release_app_private_key

    if secret != _RELEASE_KEY_SECRET:
        return None
    if ctx.options.release_key_file is not None:
        return _read_key_file(ctx.options.release_key_file)
    return get_release_app_private_key(settings)


def release_key_fingerprint(pem: str) -> str:
    """The fingerprint that GitHub shows for a private key of an App: `SHA256:` and the base64 of
    the SHA-256 of the DER public key, the line that `openssl rsa -pubout -outform DER` gives
    (GitHub docs, "Verifying private keys"). A fingerprint is no secret (#6769)."""
    import base64
    import hashlib

    from cryptography.hazmat.primitives import serialization

    key = serialization.load_pem_private_key(pem.encode(), password=None)
    der = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return "SHA256:" + base64.b64encode(hashlib.sha256(der).digest()).decode()


def _release_key_problem(
    session: GitHubSession, ctx: RowContext, environment: str, value: str
) -> str | None:
    """Why `value` is no key of the release App for this repository, or None when it is one (#6769).

    The key signs a JWT with the client ID of the environment variable as the issuer. `GET /app`
    must answer with the same client ID, and the App must be installed on the repository. The
    answer names the cause and never the key."""
    from devops_cli.github.app_installation import GitHubApp, app_get_page, repository_installed

    variable = _read_or_none(
        session,
        f"{_environment_path(ctx.repo, environment)}/variables/{_RELEASE_CLIENT_ID_VARIABLE}",
    )
    client_id = str((variable or {}).get("value") or "")
    if not client_id:
        return f"the environment {environment} has no variable {_RELEASE_CLIENT_ID_VARIABLE}"
    app = GitHubApp(
        app_id=client_id,
        installation_id=0,
        slug="release",
        private_key=value,
        key_source=f"--release-key-file or {_RELEASE_KEY_CREDENTIAL}",
    )
    try:
        data, _ = app_get_page(app, "/app")
        if not isinstance(data, Mapping) or data.get("client_id") != client_id:
            return f"the release key belongs to no App with the client ID {client_id}"
        if not repository_installed(app, ctx.repo):
            return f"the release App is not installed on {ctx.repo}"
    except DevOpsCLIError as exc:
        return f"GitHub refused the release key: {type(exc).__name__}"
    return None


def _secret_present(session: GitHubSession, path: str) -> bool:
    """Whether GitHub holds a secret of the name. GitHub never gives the value."""
    return _read_or_none(session, path) is not None


def _release_environment_fault(
    session: GitHubSession, repo: str, name: str, *, planned: bool
) -> str | None:
    """Why the environment `name` of `repo` may hold no release key, or None when only the
    branch main deploys to it. `planned` says that row 5 of a plan creates an absent one."""
    base = _environment_path(repo, name)
    live = _read_or_none(session, base)
    if live is None:
        return None if planned else f"the environment {name} does not exist"
    if live.get("deployment_branch_policy") == _CUSTOM_BRANCH_POLICIES:
        policies = session.paginate(
            f"{base}/deployment-branch-policies", iterable_key="branch_policies"
        )
        if [(item.get("name"), item.get("type")) for item in policies] == _MAIN_BRANCH_POLICIES:
            return None
    return f"the environment {name} does not limit deployment to the branch main"


def _release_key_fault(
    session: GitHubSession,
    ctx: RowContext,
    baseline: Baseline,
    environments: Sequence[Mapping[str, Any]],
) -> str | None:
    """The fault of the first of `environments` that gets the release key and may not hold it."""
    only = ctx.options.only
    # A plan writes nothing, and row 5 of a confirm creates each environment of the baseline.
    planned = (
        bool(_environments(baseline)) and not ctx.options.confirm and (only is None or 5 in only)
    )
    for environment in environments:
        if _RELEASE_KEY_SECRET in (environment.get("secrets") or []):
            fault = _release_environment_fault(
                session, ctx.repo, environment["name"], planned=planned
            )
            if fault is not None:
                return fault
    return None


def _unready_release_environment(repo: str, fault: str) -> Row:
    """Row 6 of a release flow whose environment for the key is absent or open: the OpenTofu
    root creates and protects `release`."""
    step = AgentStep(
        text=(
            f"Add `release.client_id` to the entry of {repo} in the OpenTofu root that holds its "
            "settings (module `github-repository` of dan-petty/infra), apply the root, and run "
            "this command again. A person applies a change that `devops tf converge` refuses"
        ),
        command="devops tf converge <root>",
        limit="1 pull request",
        review="a second agent compares the saved plan with the entry",
        document=DOC_AGENT_STEPS,
    )
    return Row(
        6,
        "Release secret",
        RowState.PERSON,
        reason=fault,
        agent_steps=(step,),
    )


def _seal_release_secret(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    settings: Settings,
    name: str,
    secret: str,
) -> tuple[list[str], PersonStep | None, Row | None]:
    """Seal `secret` into the environment `name` when it is absent or a rotation is asked. It
    returns the changes, the person step for a missing value and the failed row, if any."""
    from devops_cli.github.secrets import sync_repository_secrets

    base = _environment_path(ctx.repo, name)
    path = f"{base}/secrets/{secret}"
    if _secret_present(session, path) and not ctx.options.rotate_release_key:
        return [], None, None
    value = _secret_value(secret, ctx, settings)
    if not value:
        step = PersonStep(
            f"Store the value of {secret}: devops config set "
            f"{_RELEASE_KEY_CREDENTIAL} --from-file <file>, or give --release-key-file. "
            "One command serves each later repository; GitHub never gives a secret "
            "value back.",
            DOC_SECRETS,
            once_only=True,
        )
        return [], step, None
    if secret == _RELEASE_KEY_SECRET and ctx.options.confirm:
        problem = _release_key_problem(session, ctx, name, value)
        if problem is not None:
            return [], None, Row(6, "Release secret", RowState.FAILED, reason=problem)
    result = writer.run(
        "release-secret",
        partial(sync_repository_secrets, ctx.repo, [secret], environment=name, value=value),
        target=path,
    )
    if result is not None and (result.failed_secrets or result.missing_secrets):
        failure = Row(6, "Release secret", RowState.FAILED, reason=f"GitHub refused {secret}")
        return [], None, failure
    changes = [f"secret {secret} of environment {name}: sealed"]
    if secret == _RELEASE_KEY_SECRET:
        changes.extend(_write_fingerprint(session, writer, base, name, value))
    return changes, None, None


def release_secret_row(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    settings: Settings,
) -> Row:
    """Row 6: each secret of the release flow, sealed into its environment by the code of
    `devops gh secret sync --env`. Its value comes by reference and goes into no output."""
    skipped = _no_release_flow(6, "Release secret", ctx, baseline)
    if skipped is not None:
        return skipped
    environments = _environments(baseline) or [_RELEASE_ENVIRONMENT]
    # Each environment that gets the key passes before the first write (#10384).
    fault = _release_key_fault(session, ctx, baseline, environments)
    if fault is not None:
        return _unready_release_environment(ctx.repo, fault)
    changes: list[str] = []
    steps: list[PersonStep] = []
    for environment in environments:
        name = environment["name"]
        for secret in environment.get("secrets") or []:
            sealed, step, failure = _seal_release_secret(
                session, writer, ctx, settings, name, secret
            )
            if failure is not None:
                return failure
            changes.extend(sealed)
            if step is not None:
                steps.append(step)
    if changes:
        return Row(
            6, "Release secret", _write_state(writer), changes=tuple(changes), steps=tuple(steps)
        )
    state = RowState.PERSON if steps else RowState.PRESENT
    return Row(6, "Release secret", state, steps=tuple(steps))


def _write_fingerprint(
    session: GitHubSession, writer: RouteWriter, base: str, name: str, value: str
) -> list[str]:
    """Set the variable that records which key of the App this repository holds (#6769)."""
    try:
        wanted = release_key_fingerprint(value)
    except ValueError, TypeError:
        return []
    body = {"name": _RELEASE_FINGERPRINT_VARIABLE, "value": wanted}
    live = _read_or_none(session, f"{base}/variables/{_RELEASE_FINGERPRINT_VARIABLE}")
    if live is None:
        writer.rest("variable-create", f"{base}/variables", body)
    elif live.get("value") != wanted:
        writer.rest("variable-update", f"{base}/variables/{_RELEASE_FINGERPRINT_VARIABLE}", body)
    else:
        return []
    return [f"variable {_RELEASE_FINGERPRINT_VARIABLE} of environment {name}: {wanted}"]


def _checks_rules(ruleset: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The required checks rules of `ruleset`."""
    return [
        rule
        for rule in (ruleset or {}).get("rules") or []
        if rule.get("type") == _REQUIRED_CHECKS_RULE
    ]


def _without_checks(live: dict[str, Any] | None, dropped: tuple[str, ...]) -> dict[str, Any] | None:
    """`live` without the required check entries of `dropped`, as the merge of row 10 reads it."""
    if live is None or not dropped:
        return live
    gone = frozenset(dropped)
    kept = copy.deepcopy(live)
    for rule in _checks_rules(kept):
        parameters = rule.setdefault("parameters", {})
        parameters["required_status_checks"] = [
            entry
            for entry in parameters.get("required_status_checks") or []
            if str(entry.get("context")) not in gone
        ]
    return kept


def _kept_live_ruleset(
    live: dict[str, Any] | None,
    own: dict[str, Any] | None,
    baseline: dict[str, Any],
    successful: tuple[str, ...],
    skipped: tuple[str, ...],
) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    """The live ruleset without each check that only a skipped check run gave or that is the leg of
    a job that ended `success`, and the names of those checks (#7318)."""
    declared = [
        str(entry.get("context")) for entry in (*_check_entries(own), *_check_entries(baseline))
    ]
    dropped = _dropped_checks(live, declared, successful, skipped)
    return _without_checks(live, dropped), dropped


def _check_entries(ruleset: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Each required check of `ruleset`."""
    return [
        entry
        for rule in _checks_rules(ruleset)
        for entry in (rule.get("parameters") or {}).get("required_status_checks") or []
    ]


def _check_base_name(name: str) -> str | None:
    """The name of the job of a matrix leg, `<job> (<values>)`, or None for another name."""
    match = _LEG_PATTERN.fullmatch(name)
    return match["base"] if match else None


def _checks_to_require(successful: tuple[str, ...], skipped: tuple[str, ...]) -> tuple[str, ...]:
    """The check names that a ruleset requires of the check runs of the template pull request.

    Only a run that ended `success` gives a name. A name that holds an unexpanded expression, such
    as the name of a skipped matrix job, and the leg of a matrix job whose own name reported, name
    a check that no pull request reports, so neither becomes required (#7318).
    """
    reported = frozenset({*successful, *skipped})
    return tuple(
        name for name in successful if "${{" not in name and _check_base_name(name) not in reported
    )


def _dropped_checks(
    live: dict[str, Any] | None,
    declared: Sequence[str],
    successful: tuple[str, ...],
    skipped: tuple[str, ...],
) -> tuple[str, ...]:
    """Each required check of `live` that the desired ruleset leaves out, because only a skipped
    check run gave it or because it is the leg of a job that ended `success` (#7318).

    A check that `declared` names, which is a check of `own` or of the baseline ruleset, stays
    required. A check that no check run names stays too: the runs of the head do not contradict
    it.
    """
    named = frozenset(declared)
    kept = frozenset(successful)
    dropped: list[str] = []
    for entry in _check_entries(live):
        name = str(entry.get("context"))
        if name in named or name in kept:
            continue
        if name in skipped or _check_base_name(name) in kept:
            dropped.append(name)
    return tuple(sorted(set(dropped)))


def _own_check_parameters(own: dict[str, Any] | None) -> dict[str, Any]:
    """Each parameter of the required checks rule of `own`, except its checks. The settings file
    of the repository wins each such parameter (#7423)."""
    return {
        key: copy.deepcopy(value)
        for rule in _checks_rules(own)
        for key, value in (rule.get("parameters") or {}).items()
        if key != "required_status_checks"
    }


def _with_required_checks(
    desired: dict[str, Any],
    own: dict[str, Any] | None,
    live: dict[str, Any] | None,
    successful: tuple[str, ...],
    skipped: tuple[str, ...],
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """`desired` with each required check of `own`, of the baseline, of the live ruleset and of
    the check runs of the template pull request (D3), and the live checks that it leaves out.

    `own` is the ruleset of the same name in the `github/repository.yaml` that the repository
    holds (#7423). It wins for each parameter of the required checks rule that it sets and for
    the entry of each check that it names. A baseline ruleset with no required checks rule gets
    the rule of `own`. No source removes a check that another source requires. A check run gives a
    name only when it ended `success`: a run that ended `skipped`, an unexpanded matrix name and
    the leg of a matrix job whose own name reported add no check (#7318). A live check that only a
    skipped check run gave, or that is the leg of a job that ended `success`, leaves the desired
    set unless `own` or the baseline names it, and the second item of the result names it.
    """
    result = copy.deepcopy(desired)
    own_rules = _checks_rules(own)
    rules = _checks_rules(result)
    if not rules and own_rules:
        added: dict[str, Any] = {"type": _REQUIRED_CHECKS_RULE, "parameters": {}}
        rules = [added]
        result["rules"] = [*(result.get("rules") or []), added]
    own_parameters = _own_check_parameters(own)
    dropped: list[str] = []
    for rule in rules:
        parameters = rule.setdefault("parameters", {})
        baseline_checks = parameters.get("required_status_checks") or []
        parameters.update(own_parameters)
        own_entries = _check_entries(own)
        declared = [str(entry.get("context")) for entry in (*own_entries, *baseline_checks)]
        gone = _dropped_checks(live, declared, successful, skipped)
        dropped.extend(gone)
        by_context: dict[str, dict[str, Any]] = {}
        for entry in [*own_entries, *baseline_checks]:
            by_context.setdefault(str(entry.get("context")), copy.deepcopy(entry))
        for entry in _check_entries(live):
            if str(entry.get("context")) not in gone:
                by_context.setdefault(str(entry.get("context")), copy.deepcopy(entry))
        for name in _checks_to_require(successful, skipped):
            by_context.setdefault(name, {"context": name})
        parameters["required_status_checks"] = [by_context[key] for key in sorted(by_context)]
    return result, tuple(sorted(set(dropped)))


def _unreported_lines(
    unreported: Mapping[str, str], required: set[str], successful: tuple[str, ...]
) -> list[str]:
    """The warning line of each check of `unreported`: the desired ruleset leaves it out, or
    another source keeps it `required`, such as a `github/repository.yaml` that is the render. A
    check that a check run of `successful` reported gets no line. For a leaf repository a
    rendered workflow does report the check, and row 9 does not write it (#10498)."""
    return [
        f"requires {check}, "
        + (
            "whose rendered workflow row 9 does not write"
            if reason == LEAF_REASON
            else "which no rendered workflow reports"
        )
        + f": {reason}; if no other workflow reports it, correct github/repository.yaml or the "
        "ruleset"
        if check in required
        else f"leaves out {check}: {reason}"
        for check, reason in unreported.items()
        if check not in successful
    ]


def _rule_index(ruleset: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Rules of `ruleset` keyed by their `type`."""
    if not ruleset:
        return {}
    return {
        str(rule["type"]): dict(rule)
        for rule in ruleset.get("rules") or ()
        if isinstance(rule, Mapping) and rule.get("type")
    }


def _rule_check_entries(rule: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Ordered check entries from a single `required_status_checks` rule."""
    if not rule:
        return []
    entries = (rule.get("parameters") or {}).get("required_status_checks") or ()
    return [dict(entry) for entry in entries if isinstance(entry, Mapping)]


def _check_contexts(rule: Mapping[str, Any] | None) -> list[str]:
    """Ordered check names from a `required_status_checks` rule."""
    return [str(entry["context"]) for entry in _rule_check_entries(rule) if "context" in entry]


def _entry_diff_lines(
    name: str,
    d_entries: Sequence[Mapping[str, Any]],
    l_entries: Sequence[Mapping[str, Any]],
) -> list[str]:
    """Concise change lines when check contexts match in set but entries differ (#7787)."""
    if differences(list(d_entries), list(l_entries)) is None:
        return []
    by_context: dict[str, list[Mapping[str, Any]]] = {}
    for entry in l_entries:
        if "context" in entry:
            by_context.setdefault(str(entry["context"]), []).append(entry)
    lines: list[str] = []
    prefix_base = f"rules.{_REQUIRED_CHECKS_RULE}.parameters.required_status_checks"
    for d_entry in d_entries:
        ctx = str(d_entry["context"]) if "context" in d_entry else ""
        candidates = by_context.get(ctx, [])
        if any(differences(d_entry, item) is None for item in candidates):
            continue
        if candidates and isinstance(entry_diff := differences(d_entry, candidates[0]), Mapping):
            label = ctx or "?"
            lines.extend(
                f"ruleset {name}: {line}"
                for line in change_lines(entry_diff, prefix=f"{prefix_base}[{label}].")
            )
    if len(l_entries) > len(d_entries):
        d_counts = Counter(str(entry["context"]) for entry in d_entries if "context" in entry)
        dups = [ctx for ctx, items in by_context.items() if len(items) > d_counts[ctx]]
        if dups:
            lines.append(
                f"ruleset {name}: {prefix_base}: remove duplicate entries ({', '.join(dups)})"
            )
    return lines or [f"ruleset {name}: {prefix_base}: update check entries"]


def _rule_without_checks(rule: Mapping[str, Any]) -> dict[str, Any]:
    """Copy of `rule` without `parameters.required_status_checks` entries for non-check diffing."""
    copied = copy.deepcopy(dict(rule))
    params = copied.get("parameters")
    if isinstance(params, dict) and "required_status_checks" in params:
        copied["parameters"] = {k: v for k, v in params.items() if k != "required_status_checks"}
    return copied


def _required_check_lines(
    name: str,
    d_rule: Mapping[str, Any],
    l_rule: Mapping[str, Any] | None,
    dropped: Sequence[str],
) -> list[str]:
    """Change lines for `required_status_checks`, reporting check names or entry diffs."""
    lines: list[str] = []
    d_checks = _check_contexts(d_rule)
    l_checks = _check_contexts(l_rule)
    if l_rule is None or set(d_checks) != set(l_checks) or dropped:
        required = ", ".join(d_checks) or "none yet"
        line = f"ruleset {name}: required checks {required}"
        if dropped:
            line = f"{line}; dropped {', '.join(dropped)}"
        lines.append(line)
    elif l_rule is not None:
        lines.extend(
            _entry_diff_lines(name, _rule_check_entries(d_rule), _rule_check_entries(l_rule))
        )
    if l_rule is not None:
        other_diff = differences(_rule_without_checks(d_rule), _rule_without_checks(l_rule))
        if other_diff:
            lines.extend(
                f"ruleset {name}: {line}"
                for line in change_lines(other_diff, prefix=f"rules.{_REQUIRED_CHECKS_RULE}.")
            )
    return lines


def _single_rule_lines(
    name: str, rtype: str, d_rule: Mapping[str, Any], l_rule: Mapping[str, Any] | None
) -> list[str]:
    """Change lines for an added or modified non-check rule of `rtype`."""
    if l_rule is None:
        params = d_rule.get("parameters")
        payload: Mapping[str, Any] = {"parameters": params} if params else {"type": rtype}
        return [
            f"ruleset {name}: {line}" for line in change_lines(payload, prefix=f"rules.{rtype}.")
        ]
    r_diff = differences(d_rule, l_rule)
    if not r_diff:
        return []
    return [f"ruleset {name}: {line}" for line in change_lines(r_diff, prefix=f"rules.{rtype}.")]


def _rule_change_lines(
    name: str,
    desired: Mapping[str, Any],
    live: Mapping[str, Any] | None,
    dropped: Sequence[str],
) -> list[str]:
    """Per-rule change lines comparing `desired` rules against `live` rules (#7445)."""
    desired_rules = _rule_index(desired)
    live_rules = _rule_index(live)
    lines: list[str] = []
    for rtype, d_rule in desired_rules.items():
        l_rule = live_rules.get(rtype)
        if rtype == _REQUIRED_CHECKS_RULE:
            lines.extend(_required_check_lines(name, d_rule, l_rule, dropped))
        else:
            lines.extend(_single_rule_lines(name, rtype, d_rule, l_rule))
    return lines


def _ruleset_change_lines(
    desired: Mapping[str, Any],
    live: Mapping[str, Any] | None,
    diff: Mapping[str, Any] | None,
    dropped: Sequence[str],
) -> list[str]:
    """Change lines for a ruleset diff: per-key lines and differing required checks (#7445)."""
    name = str(desired.get("name"))
    if live is None or diff is None:
        return _rule_change_lines(name, desired, live, dropped)
    other = {k: v for k, v in diff.items() if k != "rules"}
    lines = [f"ruleset {name}: {line}" for line in change_lines(other)]
    if "rules" in diff or dropped:
        lines.extend(_rule_change_lines(name, desired, live, dropped))
    return lines or [f"ruleset {name}: {line}" for line in change_lines(diff)]


def _feature_absent(session: GitHubSession, path: str, statuses: frozenset[int]) -> bool:
    """Whether a GET of a feature endpoint answers one of `statuses`, which mean that the plan of
    the repository has no such feature. Another error reaches the row guard."""
    try:
        session.rest("GET", path)
    except DevOpsCLIError as exc:
        if _status(exc) in statuses:
            return True
        raise
    return False


def _available_rulesets(
    session: GitHubSession, ctx: RowContext, baseline: Baseline
) -> tuple[list[dict[str, Any]], list[str]]:
    """The rulesets of `baseline` without a rule that needs a feature the repository does not
    have, and the warning line of each rule left out. A `code_quality` rule needs Code Quality,
    which row 4 reads in the same way (#10423). A `code_scanning` rule needs code scanning, which
    row 3 reads at the same endpoint (#10827)."""
    rulesets: list[dict[str, Any]] = [
        dict(ruleset) for ruleset in baseline.settings.get("rulesets") or []
    ]
    warnings: list[str] = []
    for rtype, suffix, statuses, reason in _RULE_FEATURES:
        holds = [
            ruleset
            for ruleset in rulesets
            if any(rule.get("type") == rtype for rule in ruleset.get("rules") or [])
        ]
        if not holds or not _feature_absent(session, f"/repos/{ctx.repo}/{suffix}", statuses):
            continue
        warnings.extend(
            f"ruleset {ruleset.get('name')}: the baseline adds no {rtype}: {reason}"
            for ruleset in holds
        )
        rulesets = [
            {
                **ruleset,
                "rules": [rule for rule in ruleset.get("rules") or [] if rule.get("type") != rtype],
            }
            for ruleset in rulesets
        ]
    return rulesets, warnings


def _read_quality_ruleset(session: GitHubSession, ctx: RowContext) -> Any | None:
    """The live ruleset `quality` of the repository, or None when the listing lacks it or the GET
    answers 404. `devops tf converge` moves the rules of `CONST_TF_CONVERGE_MOVED_RULES` there."""
    match = next(
        (
            item
            for item in ctx.rulesets or []
            if item.get("name") == CONST_TF_CONVERGE_QUALITY_RULESET
        ),
        None,
    )
    if match is None:
        return None
    return _read_or_none(session, f"/repos/{ctx.repo}/rulesets/{match['id']}")


def _drop_moved_rules(
    desired: dict[str, Any], quality: Mapping[str, Any] | None, baseline_main: Mapping[str, Any]
) -> None:
    """Remove from `desired` each rule that `devops tf converge` moves to a ruleset `quality` that
    holds it in force for the branches of the baseline `main` ruleset with no bypass actor (#10467)."""
    if quality is None:
        return
    moved = {
        str(rule["type"])
        for rule in baseline_main.get("rules") or []
        if rule.get("type") in CONST_TF_CONVERGE_MOVED_RULES
        and not quality_problems(quality, baseline_main, [rule])
    }
    if moved:
        desired["rules"] = [
            rule for rule in desired.get("rules") or [] if rule.get("type") not in moved
        ]


def ruleset_row(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    *,
    leaf: bool,
) -> Row:
    """Row 10: each ruleset of the baseline, with the required checks of D3 and of the
    `github/repository.yaml` that the repository holds on its default branch (#7423). The baseline
    adds no check of a workflow that a commit removed from that branch, and a warning line names
    each such check, also one that another source still requires (#10416). For a `leaf` repository,
    the baseline adds no check of any rendered workflow (#10498). The write body keeps each live rule,
    each live required check and each live value that is stricter than the baseline value, and it
    names each kept setting in a warning line (#7326). A live required check that only a skipped
    check run gave, or that is the leg of a job that ended `success`, leaves the set, and the
    change line names it after `; dropped` (#7318). A key that the reply does not hold, such as
    `bypass_actors` for a token without write access to the ruleset, is unknown: with no other
    difference the row is `not readable` (#6875). A rule of `CONST_TF_CONVERGE_MOVED_RULES` that
    the active ruleset `quality` holds for the same branches with no bypass actor is present, and
    the row plans no change to `main` for it (#10467)."""
    if ctx.plan_limited:
        step = PersonStep("Rulesets need a public repository or a paid plan.", DOC_RULESETS)
        return Row(10, "Ruleset", RowState.SKIPPED, reason=_D2_REASON, steps=(step,))
    own = read_repository_settings(session, ctx.repo, ctx.default_branch, baseline) or {}
    own_rulesets = {item.get("name"): item for item in own.get("rulesets") or []}
    changes: list[str] = []
    rulesets, warnings = _available_rulesets(session, ctx, baseline)
    unread: list[str] = []
    quality = _read_quality_ruleset(session, ctx)
    for ruleset in rulesets:
        match = next(
            (item for item in ctx.rulesets or [] if item.get("name") == ruleset.get("name")), None
        )
        live = session.rest("GET", f"/repos/{ctx.repo}/rulesets/{match['id']}") if match else None
        own_ruleset = own_rulesets.get(ruleset.get("name"))
        unreported = unreported_checks(
            session,
            ctx.repo,
            ctx.default_branch,
            baseline.files,
            [str(entry.get("context")) for entry in _check_entries(ruleset)],
            leaf=leaf,
        )
        wanted = _without_checks(ruleset, tuple(unreported)) or ruleset
        kept_live, dropped = _kept_live_ruleset(
            live, own_ruleset, wanted, ctx.successful_checks, ctx.skipped_checks
        )
        merged, kept = merge_live_ruleset(
            wanted, kept_live, _REQUIRED_CHECKS_RULE, frozenset(_own_check_parameters(own_ruleset))
        )
        desired, _ = _with_required_checks(
            merged, own_ruleset, kept_live, ctx.successful_checks, ctx.skipped_checks
        )
        if unreported:
            drop_empty_check_rules(desired)
        if ruleset.get("name") == CONST_TF_CONVERGE_MAIN_RULESET:
            _drop_moved_rules(desired, quality, ruleset)
        required = {str(entry.get("context")) for entry in _check_entries(desired)}
        warnings.extend(f"ruleset {ruleset.get('name')}: {line}" for line in kept)
        warnings.extend(
            f"ruleset {ruleset.get('name')}: {line}"
            for line in _unreported_lines(unreported, required, ctx.successful_checks)
        )
        diff: dict[str, Any] | None = None
        if match is None or live is None:
            writer.rest("ruleset-create", f"/repos/{ctx.repo}/rulesets", desired)
        else:
            diff, missing = held_differences(desired, live)
            unread.extend(f"{key} of ruleset {ruleset.get('name')}" for key in missing)
            if diff is None:
                continue
            writer.rest("ruleset-update", f"/repos/{ctx.repo}/rulesets/{match['id']}", desired)
        changes.extend(_ruleset_change_lines(desired, live, diff, dropped))
    reason, steps = _unknown(
        unread, PersonStep(_BYPASS_ACTORS_STEP.format(repo=ctx.repo), DOC_GET_RULESET)
    )
    if not changes:
        state = RowState.NOT_READABLE if unread else RowState.PRESENT
        return Row(10, "Ruleset", state, reason=reason, steps=steps, warnings=tuple(warnings))
    return Row(
        10,
        "Ruleset",
        _write_state(writer),
        changes=tuple(changes),
        warnings=tuple(warnings),
        reason=reason,
        steps=steps,
    )


__all__ = [
    "D2_STEP",
    "code_quality_row",
    "create_row",
    "environment_row",
    "preflight_row",
    "probe_rulesets",
    "read_repository",
    "release_secret_row",
    "repository_row",
    "ruleset_row",
    "security_row",
    "token_scopes",
]
