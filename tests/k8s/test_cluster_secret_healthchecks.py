"""The heartbeat ping URL of the outside Healthchecks check (#4999).

The product declares the keyring credential `healthchecks.ping_url`. The row that pushes it is
environment data (dan-petty/homelab#378), so no test here reads that row.
"""

from __future__ import annotations

from devops_cli.config.env import CREDENTIALS, credential


def test_credential_is_an_optional_managed_credential() -> None:
    """The ping URL is a managed credential in the keyring, as the Mattermost hook is."""
    declared = credential("healthchecks.ping_url")
    assert declared in CREDENTIALS
    assert declared.keyring_name == "healthchecks_ping_url"
