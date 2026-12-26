"""Rows 0, 3, 4, 6 and 10: the preflight, the settings that no OpenTofu provider holds, the release
key and the ruleset `quality`.

The OpenTofu roots of dan-petty/homelab hold each other repository setting (ADR 0041), so no row here
writes one. Each kept call names the upstream item of `integrations/terraform-provider-github` that
gives the provider the setting: a release with that item shows which call to delete. Each row
compares its own value with the live value. A private repository on the Free plan answers 403 for its
rulesets: it gets no release flow and no ruleset (D2), and the preflight adds the person step.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_GITHUB_USER_AGENT,
    CONST_TF_CONVERGE_MAIN_RULESET,
    CONST_TF_CONVERGE_QUALITY_RULESET,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubNotFoundError, GitHubRateLimitError
from devops_cli.github.onboard.model import (
    DOC_AGENT_STEPS,
    DOC_ENVIRONMENTS,
    DOC_RULESETS,
    DOC_SCOPES,
    DOC_SECRETS,
    AgentStep,
    PersonStep,
    Row,
    RowContext,
    RowState,
)
from devops_cli.tf.converge import moved_rules, quality_body

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.github.onboard.baseline import Baseline
    from devops_cli.github.onboard.routes import RouteWriter
    from devops_cli.github.session import GitHubSession

_SCOPES_HEADER: Final[str] = "x-oauth-scopes"
_NEEDED_SCOPES: Final[tuple[str, ...]] = ("repo", "workflow")
# No key of the Service App goes into a repository (#6771).
_SERVICE_APP_PREFIX: Final[str] = "SERVICE_APP_"
# The settings of rows 3 and 4, and the ruleset of row 10. The template of the repositories gives no
# other value, and no provider resource holds one.
_DEFAULT_SETUP: Final[dict[str, str]] = {"state": "configured", "query_suite": "default"}
_CODE_QUALITY_STATE: Final[dict[str, str]] = {"state": "configured"}
_NO_CODE_QUALITY_REASON: Final[str] = (
    "GitHub answers 404: the plan of the account has no Code Quality"
)
_QUALITY_RULES: Final[tuple[dict[str, Any], ...]] = (
    {"type": "code_quality", "parameters": {"severity": "errors"}},
)
_DEFAULT_BRANCH_RULESET: Final[dict[str, Any]] = {
    "target": "branch",
    "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
}
# The secret of the release key, whose value `--release-key-file` or its credential gives.
_RELEASE_KEY_SECRET: Final[str] = "RELEASE_APP_PRIVATE_KEY"  # noqa: S105  # secret name, not a credential
_RELEASE_KEY_CREDENTIAL: Final[str] = "github.release_app_private_key"
# The environment of the release flow. The OpenTofu module `github-repository` of dan-petty/infra
# creates and protects it, and it holds no secret, so row 6 seals the key (#10340).
_RELEASE_ENVIRONMENT: Final[str] = "release"
# The protection that the module gives the environment: custom branch policies, and one policy, the
# branch main. GitHub creates an environment with no protection when a workflow first names it, and
# each branch can then deploy to it, so row 6 seals the key only into a protected environment.
_CUSTOM_BRANCH_POLICIES: Final[dict[str, bool]] = {
    "protected_branches": False,
    "custom_branch_policies": True,
}
_MAIN_BRANCH_POLICIES: Final[list[tuple[str, str]]] = [("main", "branch")]
_NO_RELEASE_FLOW_REASON: Final[str] = "the baseline has no release flow"
# A PEM key is a few KiB; a larger file is no key.
_KEY_FILE_MAX_BYTES: Final[int] = 64 * 1024
_RELEASE_CLIENT_ID_VARIABLE: Final[str] = "RELEASE_APP_CLIENT_ID"
_RELEASE_FINGERPRINT_VARIABLE: Final[str] = "RELEASE_APP_KEY_FINGERPRINT"
_D2_REASON: Final[str] = (
    "a private repository on the GitHub Free plan has no rulesets and no environments (D2)"
)
D2_STEP: Final[PersonStep] = PersonStep(
    "This private repository gets no release flow on the Free plan (D2). To give it one, make it "
    "public or move the account to a paid plan, then run the command again.",
    DOC_ENVIRONMENTS,
)


def _status(exc: DevOpsCLIError) -> int | None:
    """The HTTP status of a failed request, when GitHub answered. A rate limit has the status 403
    too, and it says nothing about the plan of the repository, so it gives None."""
    if isinstance(exc, GitHubRateLimitError):
        return None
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


def _create_step(ctx: RowContext) -> AgentStep:
    """The step that makes a repository: an entry in an OpenTofu root of its owner (ADR 0041)."""
    root = f"tf/github/{ctx.options.repo.owner}"
    return AgentStep(
        text=(
            f"Add {ctx.repo} to `repositories.yaml` of the root `{root}` (a public repository) or "
            f"`{root}-private` (a private one) of dan-petty/homelab, converge the root when the "
            "entry is on its branch main, push the first commit, and run this command again"
        ),
        command="devops tf converge <root>",
        limit="1 pull request",
        review="a second agent compares the saved plan with the entry",
        document=DOC_AGENT_STEPS,
    )


def preflight_row(
    session: GitHubSession,
    ctx: RowContext,
    *,
    scopes: frozenset[str] | None,
    probe: str | None,
) -> Row:
    """Row 0: the repository exists, the scopes of the token, the probe of the rulesets, and no
    `SERVICE_APP_*` name."""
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
    agent_steps: tuple[AgentStep, ...] = ()
    names: list[str] = []
    if ctx.repo_payload is None:
        problems.append("GitHub has no repository of this name")
        agent_steps = (_create_step(ctx),)
    else:
        names = _secret_names(session, ctx.repo)
    service_names = sorted({name for name in names if name.startswith(_SERVICE_APP_PREFIX)})
    if service_names:
        problems.append(
            f"no key of the Service App goes into a repository (#6771): {', '.join(service_names)}"
        )
    if problems:
        return Row(
            0,
            "Preflight",
            RowState.FAILED,
            reason="; ".join(problems),
            steps=tuple(steps),
            agent_steps=agent_steps,
        )
    return Row(
        0, "Preflight", RowState.PRESENT, reason="; ".join(notes) or None, steps=tuple(steps)
    )


def read_repository(session: GitHubSession, ctx: RowContext) -> None:
    """Read the repository into the context: None when GitHub has no repository of the name."""
    try:
        ctx.repo_payload = session.rest("GET", f"/repos/{ctx.repo}")
    except GitHubNotFoundError:
        ctx.repo_payload = None


def _write_state(writer: RouteWriter) -> RowState:
    """The state of a row that wrote, or would write, a difference."""
    return RowState.APPLIED if writer.confirm else RowState.PENDING


# The toggles of row 3, which the row keeps on: the name, the path under the repository and the route.
_TOGGLES: Final[tuple[tuple[str, str, str], ...]] = (
    # integrations/terraform-provider-github#2399 asks for a resource.
    ("private_vulnerability_reporting", "private-vulnerability-reporting", "private-reporting-on"),
    # integrations/terraform-provider-github#2746 asks for a resource.
    ("immutable_releases", "immutable-releases", "immutable-releases-on"),
)


def _available(session: GitHubSession, path: str) -> Any:
    """The answer of a GET of a setting, or None when the plan of the repository has no such
    setting (403 or 404)."""
    try:
        return session.rest("GET", path)
    except DevOpsCLIError as exc:
        if _status(exc) in {HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND}:
            return None
        raise


def security_row(session: GitHubSession, writer: RouteWriter, ctx: RowContext) -> Row:
    """Row 3: the private reporting, the immutable releases and the CodeQL default setup. No
    provider resource holds one of them; the OpenTofu root holds the vulnerability alerts, the
    secret scanning and the permissions of the job token (ADR 0041)."""
    base = f"/repos/{ctx.repo}"
    changes: list[str] = []
    unavailable: list[str] = []
    for key, suffix, route in _TOGGLES:
        toggle = _available(session, f"{base}/{suffix}")
        if toggle is None:
            unavailable.append(key)
        elif not toggle.get("enabled"):
            writer.rest(route, f"{base}/{suffix}")
            changes.append(f"{key}: true")
    # integrations/terraform-provider-github pull request #3315 adds the resource.
    path = f"{base}/code-scanning/default-setup"
    setup = _available(session, path)
    if setup is None:
        unavailable.append("code_scanning_default_setup")
    else:
        differing = {key: value for key, value in _DEFAULT_SETUP.items() if setup.get(key) != value}
        if differing:
            writer.rest("code-scanning", path, _DEFAULT_SETUP)
            changes.extend(
                f"code_scanning_default_setup.{key}: {value}" for key, value in differing.items()
            )
    reason = f"not available on this plan: {', '.join(unavailable)}" if unavailable else None
    if not changes:
        return Row(3, "Security", RowState.PRESENT, reason=reason)
    return Row(3, "Security", _write_state(writer), changes=tuple(changes), reason=reason)


def code_quality_row(session: GitHubSession, writer: RouteWriter, ctx: RowContext) -> Row:
    """Row 4: Code Quality, which GitHub gives only on a Team or Enterprise plan.
    integrations/terraform-provider-github#2877 asks for a resource."""
    path = f"/repos/{ctx.repo}/code-quality/setup"
    live = _read_or_none(session, path)
    if live is None:
        return Row(4, "Code Quality", RowState.NOT_AVAILABLE, reason=_NO_CODE_QUALITY_REASON)
    if live.get("state") == _CODE_QUALITY_STATE["state"]:
        return Row(4, "Code Quality", RowState.PRESENT)
    writer.rest("code-quality", path, dict(_CODE_QUALITY_STATE))
    return Row(4, "Code Quality", _write_state(writer), changes=("state: configured",))


def _release_environment_path(repo: str) -> str:
    return f"/repos/{repo}/environments/{_RELEASE_ENVIRONMENT}"


def _read_or_none(session: GitHubSession, path: str) -> Any:
    """The answer of a GET, or None on 404."""
    try:
        return session.rest("GET", path)
    except GitHubNotFoundError:
        return None


def _read_key_file(path: Any) -> str:
    """The text of the key file, refused when it is too large to be a key. The error names the
    path only."""
    size = path.stat().st_size
    if size > _KEY_FILE_MAX_BYTES:
        raise DevOpsCLIError(f"{path} is {size} bytes, too large to be a private key.")
    return str(path.read_text(encoding="utf-8"))


def _release_key(ctx: RowContext, settings: Settings) -> str | None:
    """The release key: the key file, else the credential."""
    from devops_cli.config.settings import get_release_app_private_key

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


def _release_key_problem(session: GitHubSession, ctx: RowContext, value: str) -> str | None:
    """Why `value` is no key of the release App for this repository, or None when it is one (#6769).

    The key signs a JWT with the client ID of the environment variable as the issuer. `GET /app`
    must answer with the same client ID, and the App must be installed on the repository. The
    answer names the cause and never the key."""
    from devops_cli.github.app_installation import GitHubApp, app_get_page, repository_installed

    variable = _read_or_none(
        session,
        f"{_release_environment_path(ctx.repo)}/variables/{_RELEASE_CLIENT_ID_VARIABLE}",
    )
    client_id = str((variable or {}).get("value") or "")
    if not client_id:
        return (
            f"the environment {_RELEASE_ENVIRONMENT} has no variable {_RELEASE_CLIENT_ID_VARIABLE}"
        )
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


def _release_environment_fault(session: GitHubSession, repo: str) -> str | None:
    """Why the environment `release` of `repo` may hold no release key, or None when only the
    branch main deploys to it."""
    base = _release_environment_path(repo)
    live = _read_or_none(session, base)
    if live is None:
        return f"the environment {_RELEASE_ENVIRONMENT} does not exist"
    if live.get("deployment_branch_policy") == _CUSTOM_BRANCH_POLICIES:
        policies = session.paginate(
            f"{base}/deployment-branch-policies", iterable_key="branch_policies"
        )
        if [(item.get("name"), item.get("type")) for item in policies] == _MAIN_BRANCH_POLICIES:
            return None
    return f"the environment {_RELEASE_ENVIRONMENT} does not limit deployment to the branch main"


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


def release_secret_row(
    session: GitHubSession,
    writer: RouteWriter,
    ctx: RowContext,
    baseline: Baseline,
    settings: Settings,
) -> Row:
    """Row 6: the release key, sealed into the environment `release` by the code of `devops gh
    secret sync --env` when it is absent or a rotation is asked. Its value comes by reference and
    goes into no output."""
    from devops_cli.github.secrets import sync_repository_secrets

    name = "Release secret"
    if ctx.plan_limited:
        return Row(6, name, RowState.SKIPPED, reason=_D2_REASON)
    if not baseline.release_flow:
        return Row(6, name, RowState.SKIPPED, reason=_NO_RELEASE_FLOW_REASON)
    fault = _release_environment_fault(session, ctx.repo)
    if fault is not None:
        return _unready_release_environment(ctx.repo, fault)
    path = f"{_release_environment_path(ctx.repo)}/secrets/{_RELEASE_KEY_SECRET}"
    # GitHub says that it holds a secret of the name, and it never gives the value.
    if _read_or_none(session, path) is not None and not ctx.options.rotate_release_key:
        return Row(6, name, RowState.PRESENT)
    value = _release_key(ctx, settings)
    if not value:
        step = PersonStep(
            f"Store the value of {_RELEASE_KEY_SECRET}: devops config set "
            f"{_RELEASE_KEY_CREDENTIAL} --from-file <file>, or give --release-key-file. "
            "One command serves each later repository; GitHub never gives a secret "
            "value back.",
            DOC_SECRETS,
            once_only=True,
        )
        return Row(6, name, RowState.PERSON, steps=(step,))
    if ctx.options.confirm:
        problem = _release_key_problem(session, ctx, value)
        if problem is not None:
            return Row(6, name, RowState.FAILED, reason=problem)
    result = writer.run(
        "release-secret",
        partial(
            sync_repository_secrets,
            ctx.repo,
            [_RELEASE_KEY_SECRET],
            environment=_RELEASE_ENVIRONMENT,
            value=value,
        ),
        target=path,
    )
    if result is not None and (result.failed_secrets or result.missing_secrets):
        return Row(6, name, RowState.FAILED, reason=f"GitHub refused {_RELEASE_KEY_SECRET}")
    changes = [
        f"secret {_RELEASE_KEY_SECRET} of environment {_RELEASE_ENVIRONMENT}: sealed",
        *_write_fingerprint(session, writer, ctx.repo, value),
    ]
    return Row(6, name, _write_state(writer), changes=tuple(changes))


def _write_fingerprint(
    session: GitHubSession, writer: RouteWriter, repo: str, value: str
) -> list[str]:
    """Set the variable that records which key of the App this repository holds (#6769). The
    OpenTofu module holds the other variable of the environment and leaves this one out."""
    try:
        wanted = release_key_fingerprint(value)
    except ValueError, TypeError:
        return []
    base = f"{_release_environment_path(repo)}/variables"
    body = {"name": _RELEASE_FINGERPRINT_VARIABLE, "value": wanted}
    live = _read_or_none(session, f"{base}/{_RELEASE_FINGERPRINT_VARIABLE}")
    if live is None:
        writer.rest("fingerprint-create", base, body)
    elif live.get("value") != wanted:
        writer.rest("fingerprint-update", f"{base}/{_RELEASE_FINGERPRINT_VARIABLE}", body)
    else:
        return []
    return [
        f"variable {_RELEASE_FINGERPRINT_VARIABLE} of environment {_RELEASE_ENVIRONMENT}: {wanted}"
    ]


def _converge_step(repo: str) -> AgentStep:
    """The step that moves the rules of `main` that the provider cannot hold to `quality`."""
    return AgentStep(
        text=(
            f"Converge the OpenTofu root that holds {repo}: it moves `code_quality` and "
            f"`code_coverage` from the ruleset `{CONST_TF_CONVERGE_MAIN_RULESET}` to the ruleset "
            f"`{CONST_TF_CONVERGE_QUALITY_RULESET}`"
        ),
        command="devops tf converge <root>",
        limit="1 pull request",
        review="a second agent compares the saved plan with the entry",
        document=DOC_AGENT_STEPS,
    )


def quality_ruleset_row(session: GitHubSession, writer: RouteWriter, ctx: RowContext) -> Row:
    """Row 10: the ruleset `quality` with the rule `code_quality`, created when the repository has
    none and never written again. The row sends no write to the ruleset `main`, which the OpenTofu
    root holds. A `main` that still holds a rule of `quality` waits for `devops tf converge`, which
    makes `quality` from it. integrations/terraform-provider-github#3664 asks for the rule."""
    name = "Quality ruleset"
    if ctx.plan_limited:
        step = PersonStep("Rulesets need a public repository or a paid plan.", DOC_RULESETS)
        return Row(10, name, RowState.SKIPPED, reason=_D2_REASON, steps=(step,))
    if ctx.rulesets is None:
        return Row(10, name, RowState.NOT_READABLE, reason="the rulesets were not read")
    found = {str(item.get("name")): item for item in ctx.rulesets}
    if CONST_TF_CONVERGE_QUALITY_RULESET in found:
        return Row(10, name, RowState.PRESENT)
    path = f"/repos/{ctx.repo}/rulesets"
    main = found.get(CONST_TF_CONVERGE_MAIN_RULESET)
    if main is not None:
        moved = moved_rules(session.rest("GET", f"{path}/{main['id']}"))
        if moved:
            kinds = ", ".join(str(rule["type"]) for rule in moved)
            return Row(
                10,
                name,
                RowState.PERSON,
                reason=f"the ruleset {CONST_TF_CONVERGE_MAIN_RULESET} still holds {kinds}",
                agent_steps=(_converge_step(ctx.repo),),
            )
    if _read_or_none(session, f"/repos/{ctx.repo}/code-quality/setup") is None:
        return Row(10, name, RowState.NOT_AVAILABLE, reason=_NO_CODE_QUALITY_REASON)
    writer.rest("ruleset-create", path, quality_body(_DEFAULT_BRANCH_RULESET, _QUALITY_RULES))
    change = f"ruleset {CONST_TF_CONVERGE_QUALITY_RULESET}: created with code_quality"
    return Row(10, name, _write_state(writer), changes=(change,))


__all__ = [
    "D2_STEP",
    "code_quality_row",
    "preflight_row",
    "probe_rulesets",
    "quality_ruleset_row",
    "read_repository",
    "release_secret_row",
    "security_row",
    "token_scopes",
]
