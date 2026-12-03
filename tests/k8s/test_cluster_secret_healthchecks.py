"""The heartbeat ping URL of the outside Healthchecks check (#4999).

The product declares the keyring credential `healthchecks.ping_url`. The row that pushes it is
environment data, so these tests read it from the fixture `cluster-secrets.toml`.
"""

from __future__ import annotations

import pytest

from devops_cli.config.env import CREDENTIALS, credential
from devops_cli.k8s.cluster_secrets import (
    KeyringSource,
    load_cluster_secrets_table,
)
from devops_cli.k8s.secret_push import PushOptions, plan_push
from tests.support.cluster_secret_fakes import FakeCluster
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake

pytestmark = pytest.mark.usefixtures("environment_repo")

REF = "monitoring/alertmanager-healthchecks"
PING_URL = "https://hc-ping.example.com/00000000-0000-0000-0000-000000000000"


def _row():
    (row,) = [s for s in load_cluster_secrets_table() if s.ref == REF]
    return row


def test_credential_is_an_optional_managed_credential() -> None:
    """The ping URL is a managed credential in the keyring, as the Mattermost hook is."""
    declared = credential("healthchecks.ping_url")
    assert declared in CREDENTIALS
    assert declared.keyring_name == "healthchecks_ping_url"


def test_row_is_one_optional_url_entry_of_stack_infra() -> None:
    """The row sits in stack infra with one optional `url` entry from the credential."""
    row = _row()
    assert (row.namespace, row.name, row.stack, row.restarts) == (
        "monitoring",
        "alertmanager-healthchecks",
        "infra",
        (),
    )
    (entry,) = row.entries
    assert (entry.key, entry.required, entry.source) == (
        "url",
        False,
        KeyringSource.for_credential("healthchecks.ping_url"),
    )


def test_a_missing_ping_url_skips_the_row_and_a_stored_one_creates_it(
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
) -> None:
    """With no keyring value the entry is skipped and names the command; with one it is created."""
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    cluster = FakeCluster()
    cluster.namespaces.add("monitoring")
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=cluster))
    keyring_store.values.clear()
    options = PushOptions(context="test-ctx")

    (before,) = plan_push([_row()], options).secrets[0].entries
    keyring_store.values["healthchecks_ping_url"] = PING_URL
    (after,) = plan_push([_row()], options).secrets[0].entries

    assert (before.state.value, "devops config set healthchecks.ping_url" in before.problem) == (
        "skipped",
        True,
    )
    assert (after.state.value, after.value) == ("created", PING_URL)
