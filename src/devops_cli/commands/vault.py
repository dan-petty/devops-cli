"""CLI command module for HashiCorp Vault enterprise secret broker."""

from __future__ import annotations

import os
import re
from typing import Annotated

import typer

from devops_cli.config.constants import (
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_VAULT_AUTH_METHODS,
    CONST_VAULT_LOGIN_KEYRING_KEY,
)
from devops_cli.config.os_keyring import (
    SecretStorageError,
    keyring_delete,
    keyring_read,
    keyring_write,
    require_persistent_keyring,
)
from devops_cli.core.cli import new_typer
from devops_cli.core.paths import validate_no_path_traversal
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.exceptions.vault import VaultConfigurationError, VaultError
from devops_cli.lang import HELP
from devops_cli.models.vault import (
    VaultAuthResult,
    VaultSecretLookup,
    VaultStoredLogin,
    VaultSyncReport,
)
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.security.vault_broker import VaultSecretBroker
from devops_cli.security.vault_lease import (
    login_approle,
    login_kubernetes,
    reset_lease_registry,
    revoke_lease,
    revoke_self,
)
from devops_cli.security.vault_plans import (
    plan_vault_get,
    plan_vault_leases,
    plan_vault_login,
    plan_vault_logout,
    plan_vault_set,
    plan_vault_status,
    plan_vault_sync,
)

VAULT_PATH_PATTERN = re.compile(r"^(?:vault://)?[a-zA-Z0-9_\-./#]+$")

# Where a token comes from when a run cannot keep one in the OS keyring.
_NO_STORE_HINT = (
    "Run `devops vault login --no-store` to check the credentials without keeping a token. Runs "
    "without an OS keyring, such as CI runners and pods, take VAULT_TOKEN from their platform's "
    "Vault integration."
)


def _validate_vault_path(path: str) -> None:
    """Validate Vault secret path format and reject path traversal sequences."""
    clean = path.strip()
    if not clean:
        raise VaultConfigurationError("Vault secret path cannot be empty.")
    validate_no_path_traversal(
        clean,
        error_cls=VaultConfigurationError,
        label="Vault secret path",
    )
    if not VAULT_PATH_PATTERN.match(clean):
        raise VaultConfigurationError(f"Vault secret path contains invalid characters: '{path}'")


app = new_typer(help="Enterprise HashiCorp Vault secret broker commands", no_args_is_help=False)
token_app = new_typer(help="Manage HashiCorp Vault tokens", no_args_is_help=True)
leases_app = new_typer(help="Manage HashiCorp Vault dynamic secret leases", no_args_is_help=True)
app.add_typer(token_app, name="token")
app.add_typer(leases_app, name="leases")


@app.command("health")
@dry_run_class("request-plan")
def vault_status(
    vault_addr: Annotated[
        str | None,
        typer.Option("--addr", "-a", help="Vault cluster HTTP API address"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Inspect HashiCorp Vault cluster health and initialization status.

    The health endpoint needs no token, and none is sent. The Token row names where the token
    other commands would use comes from, and why a stored token is not used for this address.
    """
    broker = VaultSecretBroker(vault_addr=vault_addr)

    if dry_run or is_dry_run():
        render_request_plan(
            "Planned requests for devops vault health (DRY RUN):",
            plan_vault_status(broker.vault_addr),
        )
        return None

    status = broker.get_status()
    columns = [("Property", "bold"), "Value"]
    rows = [
        ["Vault Address", broker.vault_addr],
        ["Initialized", "✓ Yes" if status.initialized else "✗ No"],
        ["Sealed", "✗ Sealed" if status.sealed else "✓ Unsealed"],
        ["Version", status.version or "Unknown"],
        ["Cluster", status.cluster_name or "N/A"],
        ["Health", "✓ Healthy" if status.is_healthy else "✗ Degraded"],
        ["Token", broker.token_source.describe()],
    ]
    if status.error_message:
        rows.append(["Error", status.error_message])

    print_table("HashiCorp Vault Cluster Status", columns=columns, rows=rows)
    return None


@app.command("read")
@dry_run_class("request-plan")
def vault_get(
    path: Annotated[
        str,
        typer.Argument(
            help="Vault secret path (e.g. secret/data/myapp or vault://secret/data/myapp#token)"
        ),
    ],
    key: Annotated[
        str | None,
        typer.Option("--key", "-k", help="Specific secret field key to extract"),
    ] = None,
    show: Annotated[
        bool,
        typer.Option("--show", help="Display secret in plain text without masking"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Fetch a secret from Vault, or from the OS keyring when Vault cannot answer.

    The keyring answers only with no usable token, when Vault has no value at the path, or when
    Vault is unreachable; never after Vault rejects the token. The output names the source.
    """
    try:
        _validate_vault_path(path)
    except (ValueError, VaultConfigurationError) as exc:
        print_error(mask_secrets(str(exc)), prefix=False)
        raise typer.Exit(1) from exc
    broker = VaultSecretBroker()

    if dry_run or is_dry_run():
        render_request_plan(
            f"Planned requests for devops vault read {path} (DRY RUN):",
            plan_vault_get(path, broker.vault_addr),
        )
        return None

    lookup = broker.get_secret(path, key=key)
    if lookup.value is None:
        print_error(
            f"Secret not found at '{path}' (checked: {', '.join(lookup.checked)}; "
            f"{lookup.fallback_reason}).",
            prefix=False,
            safe=True,
        )
        raise typer.Exit(1)
    _render_secret(path, key, lookup, show=show)
    return None


def _render_secret(path: str, key: str | None, lookup: VaultSecretLookup, *, show: bool) -> None:
    """Print a found secret, masked unless asked, with the source that answered."""
    if isinstance(lookup.value, dict):
        columns = [("Field", "bold"), "Value"]
        rows = [[k, str(v) if show else "***REDACTED***"] for k, v in lookup.value.items()]
        print_table(f"Vault Secrets: {path} (from {lookup.source})", columns=columns, rows=rows)
    else:
        display_val = str(lookup.value) if show else "***REDACTED***"
        print_success(f"{key or 'Secret'} (from {lookup.source}): {display_val}")
    if lookup.fallback_reason:
        print_info(f"Answered from the OS keyring: {lookup.fallback_reason}.", safe=True)


@app.command("write")
@dry_run_class("request-plan")
def vault_set(
    path: Annotated[
        str,
        typer.Argument(help="Vault secret path (e.g. secret/data/myapp)"),
    ],
    key_values: Annotated[
        list[str],
        typer.Argument(help="Key-value pairs to store (format: KEY=VALUE)"),
    ],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Store secret key-value pairs in HashiCorp Vault KV-v2 engine."""
    try:
        _validate_vault_path(path)
    except (ValueError, VaultConfigurationError) as exc:
        print_error(mask_secrets(str(exc)), prefix=False)
        raise typer.Exit(1) from exc
    broker = VaultSecretBroker()
    payload: dict[str, str] = {}

    for kv in key_values:
        if "=" in kv:
            k, v = kv.split("=", 1)
            payload[k.strip()] = v.strip()

    if not payload:
        print_error("No valid KEY=VALUE pairs provided.", prefix=False)
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        render_request_plan(
            f"Planned requests for devops vault write {path} (DRY RUN):",
            plan_vault_set(path, list(payload.keys()), broker.vault_addr),
        )
        return None

    broker.set_secret(path, payload)
    print_success(f"Successfully stored {len(payload)} secret(s) at '{path}'")
    return None


@app.command("sync")
@dry_run_class("request-plan")
def vault_sync(
    path: Annotated[
        str,
        typer.Argument(help="Vault secret path to synchronize into OS Keyring"),
    ],
    keys: Annotated[
        list[str] | None,
        typer.Option("--key", "-k", help="Specific keys to sync (syncs all keys if omitted)"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Synchronize secrets from Vault into OS Keyring for offline/local CLI operations.

    Reads Vault alone. A path with no secret fails, and a field named like the entry that holds
    the `devops vault login` token is never written.
    """
    try:
        _validate_vault_path(path)
    except (ValueError, VaultConfigurationError) as exc:
        print_error(mask_secrets(str(exc)), prefix=False)
        raise typer.Exit(1) from exc
    broker = VaultSecretBroker()

    if dry_run or is_dry_run():
        render_request_plan(
            f"Planned requests for devops vault sync {path} (DRY RUN):",
            plan_vault_sync(path, broker.vault_addr),
        )
        return None

    report = broker.sync_to_keyring(path, keys=keys)
    _report_sync(path, report)
    return None


def _report_sync(path: str, report: VaultSyncReport) -> None:
    """Print what a sync stored, skipped and could not store; exit 1 when anything was lost."""
    print_success(f"Synchronized {len(report.synced)} secret(s) from '{path}' into OS Keyring")
    if report.skipped:
        print_warning(
            f"Skipped {', '.join(report.skipped)}: that keyring entry holds the token "
            "`devops vault login` stored, which sync never replaces."
        )
    if report.missing:
        print_error(f"Vault has no value for: {', '.join(report.missing)}.", prefix=False)
    if report.failed:
        print_error(f"The OS keyring did not store: {', '.join(report.failed)}.", prefix=False)
    if report.missing or report.failed:
        raise typer.Exit(1)


# =============================================================================
# Command: devops vault login
# =============================================================================


@app.command("login")
@dry_run_class("request-plan")
def vault_login(
    method: Annotated[
        str,
        typer.Option(
            "--method",
            "-m",
            help=(
                "Authentication method: approle or kubernetes. In a pod, use kubernetes with "
                "--no-store: it checks the ServiceAccount login without keeping the token, and "
                "the pod takes VAULT_TOKEN from its Vault integration."
            ),
        ),
    ] = "approle",
    role: Annotated[
        str | None, typer.Option("--role", help="Vault role name (kubernetes method)")
    ] = None,
    role_id: Annotated[str | None, typer.Option("--role-id", help="AppRole role_id")] = None,
    secret_id: Annotated[str | None, typer.Option("--secret-id", help="AppRole secret_id")] = None,
    store: Annotated[
        bool,
        typer.Option(
            "--store/--no-store",
            help=(
                "Keep the issued token in the OS keyring, for this Vault address and namespace "
                "only. --no-store checks the credentials without keeping the token: the form for "
                "CI and in-cluster runs, which take VAULT_TOKEN from their Vault integration."
            ),
        ),
    ] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Authenticate with Vault natively via AppRole or the in-cluster ServiceAccount.

    With --store, the default, the token is kept in the OS keyring with the address and namespace
    that issued it, and other vault commands use it for that Vault only. The command fails before
    logging in when no encrypted, unlocked OS keyring can keep it. The token is never printed.
    """
    if method not in CONST_VAULT_AUTH_METHODS:
        print_error(
            f"Unsupported Vault auth method '{method}'. "
            f"Choose one of: {', '.join(sorted(CONST_VAULT_AUTH_METHODS))}."
        )
        raise typer.Exit(1)

    broker = VaultSecretBroker()
    if dry_run or is_dry_run():
        render_request_plan(
            "Planned requests for devops vault login (DRY RUN):",
            plan_vault_login(
                method,
                role=role,
                role_id=role_id,
                vault_addr=broker.vault_addr,
            ),
        )
        return

    if store:
        _require_keyring_for_login()
    result = _login(method, broker, role=role, role_id=role_id, secret_id=secret_id)
    if store:
        _store_login(result.client_token, broker)

    kept = "kept the token in the OS keyring" if store else "did not keep the token (--no-store)"
    print_success(
        f"Authenticated with Vault at {broker.vault_addr} via {result.method} and {kept}. "
        f"Lease: {result.lease_duration}s, renewable: {result.renewable}, "
        f"policies: {', '.join(result.policies) or 'none'}.",
        safe=True,
    )


def _login(
    method: str,
    broker: VaultSecretBroker,
    *,
    role: str | None,
    role_id: str | None,
    secret_id: str | None,
) -> VaultAuthResult:
    """Log in with the chosen method at the broker's address and namespace."""
    if method == "kubernetes":
        return login_kubernetes(broker.vault_addr, role or "", namespace=broker.vault_namespace)
    return login_approle(
        broker.vault_addr, role_id or "", secret_id or "", namespace=broker.vault_namespace
    )


def _require_keyring_for_login() -> None:
    """Exit 1 before logging in unless an encrypted, unlocked OS keyring can keep the token."""
    try:
        require_persistent_keyring()
    except SecretStorageError as exc:
        print_error(f"Cannot keep the Vault token: {exc}. {_NO_STORE_HINT}", safe=True)
        raise typer.Exit(1) from exc


def _store_login(token: str, broker: VaultSecretBroker) -> None:
    """Keep the token in the OS keyring with the address and namespace that issued it."""
    record = VaultStoredLogin(
        token=token, vault_addr=broker.vault_addr, namespace=broker.vault_namespace
    )
    try:
        keyring_write(CONST_VAULT_LOGIN_KEYRING_KEY, record.model_dump_json())
    except SecretStorageError as exc:
        print_error(
            f"Authenticated, but could not keep the Vault token: {exc}. {_NO_STORE_HINT}",
            safe=True,
        )
        raise typer.Exit(1) from exc


# =============================================================================
# Command: devops vault token revoke-self
# =============================================================================


@token_app.command("revoke-self")
@dry_run_class("request-plan")
def vault_logout(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Revoke the token `devops vault login` stored, at the Vault that issued it, and delete it.

    The revoke goes to the address and namespace stored with the token, whatever VAULT_ADDR says
    now. The local copy is deleted even when the revoke fails, for example because Vault is
    unreachable or the token has expired, and the output says the revoke did not happen.
    """
    if dry_run or is_dry_run():
        raw_record = _read_stored_login()
        addr: str | None = None
        if raw_record is not None:
            login = _parse_stored_login(raw_record)
            if login and login.vault_addr:
                addr = login.vault_addr
        if not addr:
            addr = os.getenv("VAULT_ADDR") or os.getenv("DEVOPS_CLI_VAULT_ADDR")
        if not addr:
            addr = "https://vault.example.com:8200"
        render_request_plan(
            "Planned requests for devops vault token revoke-self (DRY RUN):",
            plan_vault_logout(vault_addr=addr),
        )
        return
    raw_record = _read_stored_login()
    if raw_record is None:
        print_success("No Vault token is stored; nothing to revoke.")
        return
    login = _parse_stored_login(raw_record)
    revoke_failure = _revoke_stored_login(login)
    _delete_stored_login()
    reset_lease_registry()
    issuer = login.issuer() if login else "the Vault that issued it"
    if revoke_failure is None:
        print_success(
            f"Revoked the stored Vault token at {issuer} and deleted it from the OS keyring.",
            safe=True,
        )
        return
    print_warning(
        f"Deleted the stored Vault token from the OS keyring, but did not revoke it at {issuer}: "
        f"{revoke_failure}. It stays valid until it expires.",
        safe=True,
    )


def _read_stored_login() -> str | None:
    """Read the stored login entry, exiting 1 when the OS keyring cannot be read."""
    try:
        require_persistent_keyring()
        return keyring_read(CONST_VAULT_LOGIN_KEYRING_KEY)
    except SecretStorageError as exc:
        print_error(f"Cannot read the stored Vault token: {exc}", safe=True)
        raise typer.Exit(1) from exc


def _parse_stored_login(raw_record: str) -> VaultStoredLogin | None:
    """Parse the stored login record; None when the entry is not one, such as a bare token."""
    from pydantic import ValidationError

    try:
        return VaultStoredLogin.model_validate_json(raw_record)
    except ValidationError:
        return None


def _revoke_stored_login(login: VaultStoredLogin | None) -> str | None:
    """Revoke the stored token at its own Vault, returning why that did not happen, if it did not.

    An entry that is not a login record names no Vault, so its token is not sent anywhere.
    """
    if login is None:
        return "the entry is not a `devops vault login` record, so it names no Vault to revoke at"
    try:
        revoke_self(login.vault_addr, login.token, login.namespace)
    except VaultError as exc:
        return exc.message
    return None


def _delete_stored_login() -> None:
    """Delete the stored login entry, exiting 1 when the OS keyring refuses."""
    try:
        keyring_delete(CONST_VAULT_LOGIN_KEYRING_KEY)
    except SecretStorageError as exc:
        print_error(f"Cannot delete the stored Vault token: {exc}", safe=True)
        raise typer.Exit(1) from exc


# =============================================================================
# Command: devops vault leases revoke
# =============================================================================


@leases_app.command("revoke")
@dry_run_class("request-plan")
def vault_leases(
    lease_id: Annotated[
        str,
        typer.Argument(help="Lease id to revoke"),
    ],
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Revoke a single Vault dynamic secret lease by id.

    Needs a usable token and fails before any request without one.
    """
    broker = VaultSecretBroker()
    if dry_run or is_dry_run():
        render_request_plan(
            "Planned requests for devops vault leases revoke (DRY RUN):",
            plan_vault_leases(lease_id, broker.vault_addr),
        )
        return

    revoke_lease(broker, lease_id)
    print_success(f"Revoked lease '{mask_secrets(lease_id)}'.")


# =============================================================================
# Command: devops vault audit-log
# =============================================================================


@app.command("audit-log")
@dry_run_class("no-external-request")
def vault_audit(
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool, typer.Option("--json", help="Emit the audit trail as JSON")
    ] = False,
) -> None:
    """Show which provider satisfied each credential lookup in this session.

    The trail records the logical secret name and the answering provider only; secret
    values are never stored or rendered.
    """
    from devops_cli.security.secrets import audit_entries

    entries = audit_entries()
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized([entry.__dict__ for entry in entries], resolved)
        return

    if not entries:
        print_success("No credential lookups have been recorded in this session.")
        return

    print_table(
        title="Credential Access Audit",
        columns=[("Credential", "accent"), "Provider", "Resolved", "Timestamp"],
        rows=[
            [
                entry.credential_id,
                entry.provider or "—",
                "yes" if entry.resolved else "no",
                entry.timestamp,
            ]
            for entry in entries
        ],
    )
