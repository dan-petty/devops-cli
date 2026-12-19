"""`devops openspec regenerate`, `new` and `archive`: wiring, output and exit code (#1844)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.lang import MESSAGES
from tests.support.fakes.openspec import VERSION_ARGS, OpenSpecFake

pytestmark = pytest.mark.live("git")

Cli = Callable[..., Any]

ARCHIVE_COMMAND = ("archive", "1930-export-widgets", "--yes")
INSTRUCTIONS_1930 = ("instructions", "apply", "--change", "1930-export-widgets", "--json")
INSTRUCTIONS_1931 = ("instructions", "apply", "--change", "1931-export-json", "--json")
INSTRUCTIONS_1932 = ("instructions", "apply", "--change", "1932-export-widgets", "--json")
# The key of OpenSpec in the `packages` of a `package-lock.json`.
LOCKED_PACKAGE = "node_modules/@fission-ai/openspec"
VALIDATE_COMMAND = ("validate", "--all", "--strict")


def _runs_after_the_settings(fake: OpenSpecFake) -> list[tuple[tuple[str, ...], Path]]:
    """The commands the fake ran after the four `config set` runs of the isolated configuration,
    each with the directory it was started in."""
    return [(call.argv, call.cwd) for call in fake.calls if call.argv[0] != "config"]


def _locked_version(tree: Path) -> str:
    """The version of OpenSpec that the `package-lock.json` of `tree` pins."""
    lock = json.loads((tree / "package-lock.json").read_text(encoding="utf-8"))
    return str(lock["packages"][LOCKED_PACKAGE]["version"])


def _move_the_pin(tree: Path, version: str) -> None:
    """Make the `package-lock.json` of `tree` pin OpenSpec at `version`."""
    lockfile = tree / "package-lock.json"
    lock = json.loads(lockfile.read_text(encoding="utf-8"))
    lock["packages"][LOCKED_PACKAGE]["version"] = version
    lockfile.write_text(json.dumps(lock), encoding="utf-8")


def test_regenerate_runs_update_under_the_isolated_profile_and_never_a_bare_update(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bare `openspec update` takes the developer's own profile, which once rewrote six of the
    eight skills and added two that write the living spec."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)

    result = cli("openspec", "update")

    assert (result.exit_code, [(call.argv, call.cwd) for call in openspec_fake.calls]) == (
        0,
        [
            (("config", "set", "telemetry.enabled", "false"), openspec_fake.calls[0].cwd),
            (("config", "set", "profile", "custom"), openspec_fake.calls[0].cwd),
            (
                ("config", "set", "workflows", '["propose", "explore", "apply", "update"]'),
                openspec_fake.calls[0].cwd,
            ),
            (("--version",), tree),
            (("update", "--force"), tree),
        ],
    )


def test_regenerate_stops_before_it_writes_when_the_binary_is_older(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A binary older than the pin of `package-lock.json` writes no skill: the command reads the
    version and stops before `openspec update --force` (#5375)."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    openspec_fake.version = "1.14.3"

    result = cli("openspec", "update")

    assert (
        result.exit_code,
        [call.argv for call in openspec_fake.calls if call.argv[0] != "config"],
    ) == (1, [("--version",)])


def test_regenerate_compares_with_the_lockfile_of_the_checkout(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pin is the `package-lock.json` of the checkout: when it moves, the binary at the old
    version writes no skill, and the output names both versions (#6409)."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    printed = _locked_version(tree)
    _move_the_pin(tree, "9.9.9")

    result = cli("openspec", "update")

    assert (
        result.exit_code,
        printed in result.output,
        "9.9.9" in result.output,
        [call.argv for call in openspec_fake.calls if call.argv[0] == "update"],
    ) == (1, True, True, [])


def test_regenerate_stops_when_the_lockfile_pins_no_openspec(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no `package-lock.json`, nothing says which OpenSpec writes the skills, so the command
    names the lockfile and the package and writes nothing."""
    tree = openspec_fake.tree("empty")
    (tree / "package-lock.json").unlink()
    monkeypatch.chdir(tree)

    result = cli("openspec", "update")

    assert (
        result.exit_code,
        "package-lock.json" in result.output,
        "@fission-ai/openspec" in result.output,
        [call.argv for call in openspec_fake.calls if call.argv[0] == "update"],
    ) == (1, True, True, [])


@pytest.mark.parametrize("stdout", ["", "locked\n"])
def test_regenerate_stops_when_the_binary_prints_no_version(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch, stdout: str
) -> None:
    """A binary that prints no version line writes no skill either, and a nonzero exit gives no
    version even when its standard output holds one (#5375, #5373)."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    printed = stdout.replace("locked", _locked_version(tree))
    openspec_fake.script(VERSION_ARGS, 1, printed, "")

    result = cli("openspec", "update")

    assert (
        result.exit_code,
        "printed no version line" in result.output,
        [call.argv for call in openspec_fake.calls if call.argv[0] != "config"],
    ) == (1, True, [("--version",)])


def test_regenerate_names_the_path_the_versions_and_the_hint(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version finding names the binary path, the printed version, the locked version and the
    install hint (#5375)."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    openspec_fake.version = "1.14.3"
    locked = _locked_version(tree)

    result = cli("openspec", "update")

    assert (
        str(openspec_fake.bin_dir / "openspec") in result.output,
        "1.14.3" in result.output,
        locked in result.output,
        MESSAGES.openspec.missing_hint in result.output,
    ) == (True, True, True, True)


def test_regenerate_names_the_openspec_that_npm_installed(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version error names the path of the binary that the command ran: the one that
    `npm ci --ignore-scripts` linked into the checkout, not the one on PATH."""
    tree = openspec_fake.tree("empty")
    program = tree / "node_modules" / ".bin" / "openspec"
    program.parent.mkdir(parents=True)
    program.write_text("#!/usr/bin/env node\n", encoding="utf-8")
    monkeypatch.chdir(tree)
    openspec_fake.version = "1.14.3"

    result = cli("openspec", "update")

    printed = "".join(result.output.split())
    assert (
        result.exit_code,
        str(program) in printed,
        str(openspec_fake.bin_dir / "openspec") in printed,
    ) == (1, True, False)


def test_regenerate_uses_the_tool_environment_and_timeout_for_the_version_run(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The version run of `regenerate` goes through `OpenSpecTool.run`, so it carries the
    opt-out environment and isolated configuration of every run (#5375)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "developer-config"))
    monkeypatch.chdir(openspec_fake.tree("empty"))

    cli("openspec", "update")

    [version_call] = [call for call in openspec_fake.calls if call.argv == VERSION_ARGS]
    assert {
        key: value
        for key, value in version_call.env.items()
        if key not in ("XDG_CONFIG_HOME", "HOME")
    } == {
        "DO_NOT_TRACK": "1",
        "OPENSPEC_NO_UPDATE_CHECK": "1",
        "OPENSPEC_TELEMETRY": "0",
        "OPEN_SPEC_INTERACTIVE": "0",
    }
    assert version_call.env["XDG_CONFIG_HOME"] != str(tmp_path / "developer-config")


def test_regenerate_in_a_dry_run_writes_and_runs_nothing(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run reports the command and starts no process."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)

    result = cli("--dry-run", "openspec", "update")

    assert (result.exit_code, openspec_fake.calls) == (0, [])


def test_archive_archives_the_change_then_validates_every_spec_and_change(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The order is the point: the validation reads what the archive wrote. The archive passes
    `--yes` and never `--skip-specs`, which a change that declares `skip_specs` does not need."""
    tree = openspec_fake.tree("archive-adds-a-spec")
    monkeypatch.chdir(tree)

    result = cli("openspec", "archive", "1930-export-widgets")

    assert (result.exit_code, "Archived 1930-export-widgets." in result.output) == (0, True)
    assert _runs_after_the_settings(openspec_fake) == [
        (INSTRUCTIONS_1930, tree),
        (ARCHIVE_COMMAND, tree),
        (VALIDATE_COMMAND, tree),
    ]


def test_archive_runs_under_the_opt_outs_and_a_configuration_directory_of_its_own(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A direct `openspec archive` would report usage and read the developer's own profile. Both
    runs opt out and read one scratch directory, which is gone when the command ends."""
    developer_config = tmp_path / "developer-config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(developer_config))
    monkeypatch.setenv("OPENSPEC_TELEMETRY", "1")
    monkeypatch.chdir(openspec_fake.tree("archive-adds-a-spec"))

    cli("openspec", "archive", "1930-export-widgets")

    [config_home] = {Path(call.env["XDG_CONFIG_HOME"]) for call in openspec_fake.calls}
    opt_outs = {
        "DO_NOT_TRACK": "1",
        "OPENSPEC_NO_UPDATE_CHECK": "1",
        "OPENSPEC_TELEMETRY": "0",
        "OPEN_SPEC_INTERACTIVE": "0",
    }
    assert (
        [
            {
                key: value
                for key, value in call.env.items()
                if key not in ("XDG_CONFIG_HOME", "HOME")
            }
            for call in openspec_fake.calls
        ],
        config_home == developer_config,
        config_home.exists(),
    ) == ([opt_outs] * 6, False, False)


def test_a_refused_archive_skips_the_validation_and_exits_1(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The tool refuses a `MODIFIED` of a spec that does not exist and changes no file, so there is
    nothing to validate: the command stops at the archive and reports why."""
    tree = openspec_fake.tree("archive-is-refused")
    monkeypatch.chdir(tree)

    result = cli("openspec", "archive", "1931-export-json")

    assert result.exit_code == 1
    assert "target spec does not exist" in result.output
    assert "Aborted. No files were changed." in result.output
    assert "The validation did not run." in result.output
    assert _runs_after_the_settings(openspec_fake) == [
        (INSTRUCTIONS_1931, tree),
        (("archive", "1931-export-json", "--yes"), tree),
    ]


def test_an_archive_that_leaves_a_spec_the_validation_fails_exits_1(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new capability without a Purpose archives with exit 0 and a placeholder, which only the
    validation fails. The command reports it, so the author fixes the spec in the same commit."""
    tree = openspec_fake.tree("archive-leaves-a-placeholder-purpose")
    monkeypatch.chdir(tree)

    result = cli("openspec", "archive", "1932-export-widgets")

    assert result.exit_code == 1
    assert "Purpose section is still a placeholder" in result.output
    assert "The archive is applied." in result.output
    assert _runs_after_the_settings(openspec_fake) == [
        (INSTRUCTIONS_1932, tree),
        (("archive", "1932-export-widgets", "--yes"), tree),
        (VALIDATE_COMMAND, tree),
    ]


def test_a_failed_validation_names_the_failing_spec_after_a_dozen_passing_ones(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`validate` prints a line for each passing spec on standard output and the failure on
    standard error. A tree of a dozen specs fills 256 characters with the passing lines, so the
    command prints the whole output: the author sees which spec failed and why."""
    tree = openspec_fake.tree("archive-leaves-a-placeholder-purpose")
    failed = openspec_fake.scenarios["archive-leaves-a-placeholder-purpose"][VALIDATE_COMMAND]
    passing = "".join(f"✓ spec/capability-{number:02d}\n" for number in range(12))
    openspec_fake.script(VALIDATE_COMMAND, 1, passing + failed.stdout, failed.stderr)
    monkeypatch.chdir(tree)

    result = cli("openspec", "archive", "1932-export-widgets")

    assert len(passing + failed.stdout) > 256
    assert (
        result.exit_code,
        "✗ spec/widget-export" in result.output,
        "Purpose section is still a placeholder" in result.output,
        "Do not run the archive again." in result.output,
    ) == (1, True, True, True)


def test_the_commands_are_registered_under_openspec(cli: Cli) -> None:
    """`devops openspec --help` lists all registered OpenSpec commands."""
    result = cli("openspec", "--help")

    assert (result.exit_code, sorted(re.findall(r"^│ (\w+) ", result.output, re.MULTILINE))) == (
        0,
        ["archive", "instructions", "list", "new", "show", "status", "update", "validate"],
    )


def test_validate_passes_flags_and_change_name_through_openspec_tool(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops openspec validate` forwards flags, positional item, exit code, and isolated env."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    openspec_fake.script(("validate", "--all", "--strict"), 3, stderr="invalid spec\n")
    openspec_fake.script(("validate", "my-change"), 0, stdout="ok\n")

    res_all = cli("openspec", "validate", "--all", "--strict")
    assert res_all.exit_code == 3
    assert ("validate", "--all", "--strict") in [c.argv for c in openspec_fake.calls]

    res_one = cli("openspec", "validate", "my-change")
    assert res_one.exit_code == 0
    assert ("validate", "my-change") in [c.argv for c in openspec_fake.calls]


def test_list_show_status_and_instructions_pass_through_unchanged(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`list`, `show`, `status`, and `instructions` forward args, isolate config, and preserve output."""
    tree = openspec_fake.tree("empty")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "developer-config"))
    monkeypatch.chdir(tree)

    payload = '{"changes":[{"name":"demo"}]}\n'
    openspec_fake.script(("list", "--json"), 0, stdout=payload)
    openspec_fake.script(("show", "my-change"), 0, stdout="change details\n")
    openspec_fake.script(("status", "--change", "my-change"), 2, stderr="status err\n")
    openspec_fake.script(("instructions", "apply", "--change", "my-change"), 0, stdout="apply\n")

    res_list = cli("openspec", "list", "--json")
    assert (res_list.exit_code, res_list.stdout) == (0, payload)

    res_show = cli("openspec", "show", "my-change")
    assert (res_show.exit_code, res_show.stdout) == (0, "change details\n")

    res_status = cli("openspec", "status", "--change", "my-change")
    assert res_status.exit_code == 2

    res_instr = cli("openspec", "instructions", "apply", "--change", "my-change")
    assert (res_instr.exit_code, res_instr.stdout) == (0, "apply\n")

    for call in openspec_fake.calls:
        assert call.env["XDG_CONFIG_HOME"] != str(tmp_path / "developer-config")
        assert call.env["DO_NOT_TRACK"] == "1"
        assert call.env["OPENSPEC_TELEMETRY"] == "0"
        assert call.env["OPENSPEC_NO_UPDATE_CHECK"] == "1"
        assert call.env["OPEN_SPEC_INTERACTIVE"] == "0"


def test_validate_opens_no_socket(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read pass-through entries open no network socket (#5227)."""
    import socket

    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    openspec_fake.script(("validate",), 0, stdout="valid\n")

    def _deny_connect(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network socket must not be used")

    monkeypatch.setattr(socket.socket, "connect", _deny_connect)
    res = cli("openspec", "validate")
    assert res.exit_code == 0


def test_update_forwards_json_and_regenerate_exits_2_with_hint(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`update --json` forwards `--force --json`; `regenerate` exits 2 pointing to `update`."""
    tree = openspec_fake.tree("empty")
    monkeypatch.chdir(tree)
    openspec_fake.script(("update", "--force", "--json"), 4, stdout='{"planned":[]}\n')

    res_update = cli("openspec", "update", "--json")
    assert res_update.exit_code == 4
    assert '{"planned":[]}' in res_update.stdout
    assert _runs_after_the_settings(openspec_fake) == [
        (VERSION_ARGS, tree),
        (("update", "--force", "--json"), tree),
    ]

    before = len(openspec_fake.calls)
    res_regen = cli("openspec", "regenerate")
    assert res_regen.exit_code == 2
    assert "devops openspec update" in res_regen.output
    assert len(openspec_fake.calls) == before


def test_archive_flags_dry_run_and_refused_no_validate(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`archive` forwards `--skip-specs` and `--json`, keeps `--yes`, and refuses `--no-validate`."""
    import shutil

    tree = openspec_fake.tree("archive-adds-a-spec")
    monkeypatch.chdir(tree)

    res_refused = cli("openspec", "archive", "1930-export-widgets", "--no-validate")
    assert res_refused.exit_code == 2
    assert "openspec validate --all --strict" in res_refused.output
    assert openspec_fake.calls == []

    res_dry = cli("openspec", "archive", "1930-export-widgets", "--skip-specs", "--dry-run")
    assert res_dry.exit_code == 0
    assert "openspec archive 1930-export-widgets --yes --skip-specs" in res_dry.output
    assert "openspec validate --all --strict" in res_dry.output
    assert openspec_fake.calls == []

    def _move(cwd: Path) -> None:
        src = cwd / "openspec/changes/1930-export-widgets"
        dst = cwd / "openspec/changes/archive/2026-12-05-1930-export-widgets"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, dst)

    openspec_fake.script(
        ("archive", "1930-export-widgets", "--yes", "--skip-specs", "--json"),
        0,
        stdout='{"archived":true}\n',
        effect=_move,
    )
    res_archive = cli("openspec", "archive", "1930-export-widgets", "--skip-specs", "--json")
    assert (res_archive.exit_code, res_archive.stdout) == (0, '{"archived":true}\n')
    assert _runs_after_the_settings(openspec_fake) == [
        (INSTRUCTIONS_1930, tree),
        (("archive", "1930-export-widgets", "--yes", "--skip-specs", "--json"), tree),
        (VALIDATE_COMMAND, tree),
    ]


def test_new_stays_project_scaffold_and_mcp_exposes_read_only_rows(
    cli: Cli, openspec_fake: OpenSpecFake
) -> None:
    """`new` keeps project form; MCP exposes read-only `openspec validate` and `openspec list`."""
    import asyncio

    from devops_cli.ai.mcp.server import mcp
    from devops_cli.core.passthrough import REGISTRY
    from devops_cli.openspec.tool import OpenSpecTool

    res_new = cli("openspec", "new", "1234", "--title", "feat(core): demo", "--dry-run")
    assert res_new.exit_code == 0
    assert openspec_fake.calls == []

    for verb in ("validate", "list", "show", "status", "instructions"):
        entry = REGISTRY[f"openspec {verb}"]
        assert entry.mode == "read"
        assert entry.runner is OpenSpecTool.run

    tools = {t.name: t for t in asyncio.run(mcp._list_tools())}
    assert tools["openspec_validate"].annotations.read_only_hint is True
    assert tools["openspec_list"].annotations.read_only_hint is True
