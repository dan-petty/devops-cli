"""Step-shell usage-error ledger forwarding into job telemetry (#5453)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.otlp import FakeCollector, plain_attributes

pytestmark = pytest.mark.usefixtures("keyring_store")

_COUNTER = "devops_cli_usage_error_total"
_LOG_BODY = "cli_usage_error"
_TEST_VERSION = "0.1.0"


def _ledger_file(home: Path) -> Path:
    return home / ".local" / "share" / "devops-cli" / "usage-errors.jsonl"


def _usage_payload(
    *,
    kind: str = "unknown_command",
    command_path: str = "ci",
    name: str | None = "constructz",
    suggestion: str | None = "constructs",
    hinted: bool = False,
    caller: str = "agent",
    agent_tool: str | None = "devops_implement",
    version: str = _TEST_VERSION,
) -> dict[str, Any]:
    return {
        "at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "kind": kind,
        "command_path": command_path,
        "name": name,
        "suggestion": suggestion,
        "hinted": hinted,
        "caller": caller,
        "agent_tool": agent_tool,
        "version": version,
    }


def _usage_logs(otlp: FakeCollector) -> list[dict[str, Any]]:
    return [
        {k: v for k, v in plain_attributes(record["attributes"]).items() if k.startswith("usage.")}
        for record in otlp.log_records
        if record["body"]["stringValue"] == _LOG_BODY
    ]


def test_ledger_drain_reads_complete_lines_from_byte_offset_and_resets_on_shrink(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Drainer emits only complete lines from the last byte offset and resets on shrink."""
    from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    line1 = json.dumps(_usage_payload(name="constructz", suggestion="constructs"))
    line2 = json.dumps(
        _usage_payload(
            kind="unknown_option", command_path="pr", name="--repoo", suggestion="--repo"
        )
    )
    line3 = json.dumps(_usage_payload(command_path="k8s", name="badsub", suggestion=None))
    line4 = json.dumps(_usage_payload(command_path="gh", name="prr", suggestion="pr"))

    split = len(line2) // 2
    target.write_text(f"{line1}\n{line2[:split]}", encoding="utf-8")

    drainer = ImplementUsageLedger()
    first = drainer.drain(home)
    assert (first.emitted, first.dropped, len(_usage_logs(otlp))) == (1, 0, 1)
    assert {entry["usage.command_path"] for entry in _usage_logs(otlp)} == {"ci"}

    with target.open("a", encoding="utf-8") as handle:
        handle.write(f"{line2[split:]}\n{line3}\n")

    second = drainer.drain(home)
    assert (second.emitted, second.dropped, len(_usage_logs(otlp))) == (2, 0, 3)
    assert {entry["usage.command_path"] for entry in _usage_logs(otlp)} == {"ci", "pr", "k8s"}

    target.write_text(f"{line4}\n", encoding="utf-8")
    rotated = drainer.drain(home)
    assert (rotated.emitted, rotated.dropped, len(_usage_logs(otlp))) == (1, 0, 4)
    assert {entry["usage.command_path"] for entry in _usage_logs(otlp)} == {
        "ci",
        "pr",
        "k8s",
        "gh",
    }


def test_ledger_drain_drops_unparsable_and_unknown_field_lines(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Malformed JSON, unknown fields, and invalid schema values are dropped and counted."""
    from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    unknown_field = {**_usage_payload(), "extra_arg": "unexpected-value"}
    invalid_kind = _usage_payload(kind="not_a_real_kind")
    target.write_text(
        "\n".join(
            [
                "",
                "{not json",
                json.dumps(unknown_field),
                json.dumps(invalid_kind),
                "[]",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    drainer = ImplementUsageLedger()
    result = drainer.drain(home)

    assert (result.emitted, result.dropped, drainer.emitted, drainer.dropped) == (0, 4, 0, 4)
    assert _usage_logs(otlp) == []
    assert otlp.points(_COUNTER) == []


def test_ledger_drain_sanitizes_argument_values_and_forces_agent_caller(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Argument values in name/suggestion become `<value>` and caller/agent_tool are enforced."""
    from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    arg_value = "InvalidArgValue"
    path_arg = "docs/private/notes.txt"
    payload = _usage_payload(
        command_path="ci docs/private/notes.txt",
        name=path_arg,
        suggestion=arg_value,
        caller="person",
        agent_tool="claude_code",
    )
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    drainer = ImplementUsageLedger()
    result = drainer.drain(home)

    assert (result.emitted, result.dropped) == (1, 0)
    assert _usage_logs(otlp) == [
        {
            "usage.kind": "unknown_command",
            "usage.command_path": "ci <value>",
            "usage.name": "<value>",
            "usage.suggestion": "<value>",
            "usage.hinted": False,
            "usage.caller": "agent",
            "usage.agent_tool": "devops_implement",
            "usage.version": _TEST_VERSION,
        }
    ]
    serialized = json.dumps(otlp.log_records) + json.dumps(otlp.points(_COUNTER))
    assert path_arg not in serialized
    assert arg_value not in serialized
