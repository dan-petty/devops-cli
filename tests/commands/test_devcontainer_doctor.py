"""`devops devcontainer doctor`: what a new workstation still needs (#11374).

The programs that the command asks are faked, and each answer has the shape that the real program
gave on 2026-12-25: uv 0.13.15 (`uv sync --check`) and Claude Code 2.1.347 (`claude plugin`).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.git import GitFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.workspace_clones import add_hooks, answer_clone_reads, make_clone

_UV_CHECK = ["uv", "sync", "--all-groups", "--all-extras", "--check"]
_PLUGIN = "search@market"
_PLANTED = "test-secret-value"
_KEYS = {"name", "state", "evidence", "fix"}


@pytest.fixture
def workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
    git_fake: GitFake,
    keyring_store: FakeKeyring,
) -> Path:
    """A folder with nothing to report, on a workstation with its own home folder."""
    home = tmp_path / "home"
    home.mkdir()
    (home / ".claude.json").write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("DEVOPS_MINIKUBE_AUTOSTART", "false")
    (tmp_path / ".code-workspace").write_text("{}\n", encoding="utf-8")
    config(k8s={"context": "homelab"}, github={"default_org": "my-org"})
    git_fake.answer(["git", "config", "--global"], ProcessAnswer())
    answer_clone_reads(git_fake)
    folder = tmp_path / "dev"
    folder.mkdir()
    return folder


@pytest.fixture
def doctor(
    cli: Callable[..., Any], workspace: Path
) -> Callable[..., tuple[int, list[dict[str, str]]]]:
    """Run the command, and return its exit code and the rows that need something."""

    def run() -> tuple[int, list[dict[str, str]]]:
        result = cli("devcontainer", "doctor", "--workspace", str(workspace), "--json")
        rows = json.loads(result.stdout)["rows"]
        return result.exit_code, [row for row in rows if row["state"] == "fail"]

    return run


def _python_clone(workspace: Path, git_fake: GitFake, name: str = "my-org/app") -> Path:
    """A clone with a Python project, for which uv answers as it does with and without a `.venv`."""
    clone = make_clone(workspace, name)
    (clone / "pyproject.toml").write_text('[project]\nname = "app"\n', encoding="utf-8")

    def check(call: ProcessCall) -> ProcessAnswer:
        return ProcessAnswer(returncode=0 if (Path(str(call.cwd)) / ".venv").is_dir() else 1)

    git_fake.answer(_UV_CHECK, check)
    return clone


def _turn_on_plugin(workspace: Path) -> None:
    settings = workspace / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(
        json.dumps({"enabledPlugins": {_PLUGIN: True, "off@market": False}}), encoding="utf-8"
    )


def _answer_plugins(git_fake: GitFake, listed: list[dict[str, Any]], **options: Any) -> None:
    git_fake.answer(["claude", "plugin", "list"], ProcessAnswer(stdout=json.dumps(listed)))
    git_fake.answer(
        ["claude", "plugin", "configure", _PLUGIN], ProcessAnswer(stdout=json.dumps(options))
    )


def test_a_workstation_that_needs_nothing_exits_0_with_a_row_for_each_check(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """The six checks give a row each, so a person sees what was checked."""
    result = cli("devcontainer", "doctor", "--workspace", str(workspace), "--json")

    rows = json.loads(result.stdout)["rows"]
    assert result.exit_code == 0, result.output
    assert {row["name"] for row in rows} == {
        "Environment",
        "Git hooks",
        "Settings paths",
        "Credentials",
        "Sign-ins",
        "Plugins",
    }
    assert all(set(row) == _KEYS and row["evidence"] for row in rows)


def test_a_new_clone_fails_until_the_printed_fixes_ran(
    workspace: Path, git_fake: GitFake, doctor: Callable[..., tuple[int, list[dict[str, str]]]]
) -> None:
    """The first run names both fixes, and each one starts in the workspace folder."""
    clone = _python_clone(workspace, git_fake)

    code, rows = doctor()

    assert code == 1
    assert [(row["name"], row["fix"]) for row in rows] == [
        ("Environment", "cd repos/my-org/app && uv sync --all-groups --all-extras"),
        ("Git hooks", "cd repos/my-org/app && uv run pre-commit install"),
    ]
    assert "pre-commit, commit-msg, pre-push" in rows[1]["evidence"]

    (clone / ".venv").mkdir()
    add_hooks(clone, "pre-commit", "commit-msg", "pre-push")
    assert doctor() == (0, [])


def test_a_terminal_of_80_columns_gets_each_complete_fix_on_a_line(
    cli: Callable[..., Any], workspace: Path, git_fake: GitFake
) -> None:
    """A person copies the command, so no cut and no line break of a table may be in it. The
    evidence keeps each character, on more than one line when it is long."""
    _python_clone(workspace, git_fake, "my-org/a-repository-with-a-name-that-fills-the-line")
    _turn_on_plugin(workspace)
    option = "service_account_token_of_the_monitoring_system"
    _answer_plugins(
        git_fake,
        [{"id": _PLUGIN, "enabled": True}],
        schema={option: {"required": True}},
        unconfigured=[option],
    )
    command = ("devcontainer", "doctor", "--workspace", str(workspace))
    fixes = [row["fix"] for row in json.loads(cli(*command, "--json").stdout)["rows"] if row["fix"]]

    result = cli(*command, env={"COLUMNS": "80"})

    lines = [line.strip() for line in result.output.splitlines()]
    assert max(map(len, fixes)) > 80
    assert [line for line in lines if line in fixes] == fixes
    assert "\N{HORIZONTAL ELLIPSIS}" not in result.output
    assert option in "".join(result.output.split())


def test_the_hook_row_names_only_the_missing_type(
    workspace: Path, doctor: Callable[..., tuple[int, list[dict[str, str]]]]
) -> None:
    """A clone of an old installation can lack one gate."""
    add_hooks(make_clone(workspace, "my-org/app"), "pre-commit", "commit-msg")

    code, rows = doctor()

    assert (code, [row["evidence"] for row in rows]) == (1, ["my-org/app: no pre-push hook."])


@pytest.mark.parametrize(("lock", "fix"), [(True, "npm ci"), (False, "npm install")])
def test_a_clone_with_no_node_modules_names_the_npm_command(
    workspace: Path,
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
    lock: bool,
    fix: str,
) -> None:
    """`npm ci` works only with a lock file."""
    clone = make_clone(workspace, "my-org/web", hook_config=None)
    (clone / "package.json").write_text("{}\n", encoding="utf-8")
    if lock:
        (clone / "package-lock.json").write_text("{}\n", encoding="utf-8")

    code, rows = doctor()

    assert (code, [row["fix"] for row in rows]) == (1, [f"cd repos/my-org/web && {fix}"])


def test_a_clone_of_another_owner_is_not_checked(
    workspace: Path, git_fake: GitFake, doctor: Callable[..., tuple[int, list[dict[str, str]]]]
) -> None:
    """The fixes would run the code of that owner."""
    _python_clone(workspace, git_fake, "someone/tool")

    assert doctor() == (0, [])


def test_a_pyproject_with_only_tool_settings_needs_no_environment(
    workspace: Path, git_fake: GitFake, doctor: Callable[..., tuple[int, list[dict[str, str]]]]
) -> None:
    """uv cannot sync a file with no `[project]` table, so its error is no missing environment."""
    clone = _python_clone(workspace, git_fake)
    (clone / "pyproject.toml").write_text("[tool.ruff]\n", encoding="utf-8")
    add_hooks(clone, "pre-commit", "commit-msg", "pre-push")

    assert doctor() == (0, [])


def test_an_extra_checkout_is_checked_one_time(
    workspace: Path,
    config: Callable[..., Path],
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
) -> None:
    """`gitea.extra_checkouts` can name a checkout outside the workspace, and a clone in it."""
    inside = make_clone(workspace, "my-org/app")
    outside = make_clone(workspace.parent / "other", "my-org/lib")
    config(gitea={"extra_checkouts": [str(inside), str(outside)]})

    code, rows = doctor()

    assert (code, [row["fix"] for row in rows]) == (
        1,
        [
            "cd repos/my-org/app && uv run pre-commit install",
            f"cd {outside} && uv run pre-commit install",
        ],
    )


def test_a_settings_path_that_does_not_exist_names_its_key(
    workspace: Path,
    config: Callable[..., Path],
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
) -> None:
    """The commands that read such a path leave it out with no message."""
    config(
        workspace={"file": "/nonexistent/workspace.code-workspace"},
        gitea={"extra_checkouts": ["/nonexistent/checkout"]},
        data={"dir": "/nonexistent/made-on-use"},
    )

    code, rows = doctor()

    assert code == 1
    assert [(row["name"], row["evidence"], row["fix"]) for row in rows] == [
        (
            "Settings paths",
            "workspace.file: /nonexistent/workspace.code-workspace does not exist.",
            "devops config set workspace.file <value>",
        ),
        (
            "Settings paths",
            "gitea.extra_checkouts: /nonexistent/checkout does not exist.",
            "devops config set gitea.extra_checkouts <value>",
        ),
    ]


@pytest.mark.parametrize("options", [(), ("--json",)], ids=["table", "json"])
def test_no_output_holds_the_value_of_a_credential(
    cli: Callable[..., Any],
    workspace: Path,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    options: tuple[str, ...],
) -> None:
    """The row names the key of the planted value and not the value."""
    config(gitea={"url": "https://gitea.example.com"})
    keyring_store.values["gitea_token"] = _PLANTED

    result = cli("devcontainer", "doctor", "--workspace", str(workspace), *options)

    assert (result.exit_code, _PLANTED in result.output) == (0, False)
    assert "gitea.token" in result.output


@pytest.mark.parametrize("stored", [{}, {"gitea_token": "****"}], ids=["none", "masked"])
def test_a_missing_credential_of_a_configured_service_fails(
    workspace: Path,
    config: Callable[..., Path],
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
    keyring_store: FakeKeyring,
    stored: dict[str, str],
) -> None:
    """A service that the settings do not name needs no credential. An export leaves a masked value
    in the place of a credential, and such a value is none."""
    keyring_store.values.update(stored)
    config(gitea={"url": "https://gitea.example.com"})

    code, rows = doctor()

    assert (code, [(row["name"], row["fix"]) for row in rows]) == (
        1,
        [("Credentials", "devops config set gitea.token")],
    )
    assert "gitea.token" in rows[0]["evidence"]


@pytest.mark.parametrize(
    ("repository", "keys"),
    [
        (
            "s3:https://s3.example.com/agent-state",
            ["backup_password", "backup_access_key_id", "backup_secret_access_key"],
        ),
        ("/srv/agent-state", ["backup_password"]),
    ],
    ids=["s3", "folder"],
)
def test_a_backup_repository_needs_its_credentials(
    workspace: Path,
    config: Callable[..., Path],
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
    repository: str,
    keys: list[str],
) -> None:
    """The backup of the agent state needs the keys of S3 only for an S3 repository."""
    config(devcontainer={"backup_repository": repository})

    code, rows = doctor()

    assert (code, [(row["name"], row["fix"]) for row in rows]) == (
        1,
        [("Credentials", f"devops config set devcontainer.{key}") for key in keys],
    )


def test_a_locked_keyring_is_a_warning(
    cli: Callable[..., Any],
    workspace: Path,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    git_fake: GitFake,
) -> None:
    """A locked keyring hides the credentials and the token of gh, so neither is known. The
    command names the unlock command, and gh does not wait for a password."""
    config(gitea={"url": "https://gitea.example.com"})
    keyring_store.locked = True

    result = cli("devcontainer", "doctor", "--workspace", str(workspace), "--json")

    warned = [row for row in json.loads(result.stdout)["rows"] if row["state"] == "warn"]
    assert (result.exit_code, [(row["name"], row["fix"]) for row in warned]) == (
        0,
        [
            ("Credentials", "devops devcontainer unlock-keyring"),
            ("Sign-ins", "devops devcontainer unlock-keyring"),
        ],
    )
    assert [call for call in git_fake.calls if call.argv[:2] == ("gh", "auth")] == []


@pytest.mark.parametrize(
    ("program", "named", "fix"),
    [
        (["gh", "auth", "status"], "GitHub", "gh auth login"),
        (["kubectl"], "homelab", "devops k8s doctor --context homelab"),
    ],
    ids=["GitHub", "cluster"],
)
@pytest.mark.parametrize(
    "answer",
    [
        ProcessAnswer(returncode=1),
        ProcessAnswer(side_effect=subprocess.TimeoutExpired("program", 60)),
        ProcessAnswer(side_effect=FileNotFoundError("program")),
    ],
    ids=["refused", "timeout", "no program"],
)
def test_a_sign_in_that_does_not_answer_fails(
    git_fake: GitFake,
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
    program: list[str],
    named: str,
    fix: str,
    answer: ProcessAnswer,
) -> None:
    """The row names the system and the command of its sign-in."""
    git_fake.answer(program, answer)

    code, rows = doctor()

    assert (code, [(row["name"], row["fix"]) for row in rows]) == (1, [("Sign-ins", fix)])
    assert named in rows[0]["evidence"]


def test_minikube_needs_no_sign_in(
    config: Callable[..., Path],
    git_fake: GitFake,
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
) -> None:
    """minikube is a cluster of the workstation itself, and a workstation can run with none."""
    config(k8s={"context": "minikube"})
    git_fake.answer(["kubectl"], ProcessAnswer(returncode=1))

    assert doctor() == (0, [])


@pytest.mark.parametrize(
    "listed",
    [[], [{"id": _PLUGIN, "enabled": True, "errors": ["not found in marketplace"]}]],
    ids=["not in the list", "with an error"],
)
def test_a_plugin_that_is_not_installed_names_the_install_command(
    workspace: Path,
    git_fake: GitFake,
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
    listed: list[dict[str, Any]],
) -> None:
    """Claude Code lists a plugin of the project settings with an error when it does not load."""
    _turn_on_plugin(workspace)
    _answer_plugins(git_fake, listed)

    code, rows = doctor()

    assert (code, [(row["name"], row["fix"]) for row in rows]) == (
        1,
        [("Plugins", f"claude plugin install {_PLUGIN} --scope project")],
    )


def test_a_required_plugin_option_with_no_value_fails_and_shows_no_value(
    cli: Callable[..., Any], workspace: Path, git_fake: GitFake
) -> None:
    """The answer of Claude Code holds the values of options that are no secret, such as an
    internal address. The row names only the required option that has no value."""
    _turn_on_plugin(workspace)
    _answer_plugins(
        git_fake,
        [{"id": _PLUGIN, "enabled": True}],
        schema={"apiKey": {"required": True, "sensitive": True}, "url": {}, "region": {}},
        inputs={"url": "https://internal.example.com"},
        configured=["url"],
        unconfigured=["apiKey", "region"],
    )

    result = cli("devcontainer", "doctor", "--workspace", str(workspace), "--json")

    rows = [row for row in json.loads(result.stdout)["rows"] if row["state"] == "fail"]
    assert (result.exit_code, rows) == (
        1,
        [
            {
                "name": "Plugins",
                "state": "fail",
                "evidence": f"{_PLUGIN}: the required option apiKey has no value.",
                "fix": f"/plugin configure {_PLUGIN}",
            }
        ],
    )
    assert "internal.example.com" not in result.output


def test_a_plugin_whose_options_are_unknown_is_a_warning(
    cli: Callable[..., Any], workspace: Path, git_fake: GitFake
) -> None:
    """An older Claude Code has no `plugin configure`, so the option can have a value."""
    _turn_on_plugin(workspace)
    _answer_plugins(git_fake, [{"id": _PLUGIN, "enabled": True}])
    git_fake.answer(["claude", "plugin", "configure"], ProcessAnswer(returncode=1))

    result = cli("devcontainer", "doctor", "--workspace", str(workspace), "--json")

    states = {row["name"]: row["state"] for row in json.loads(result.stdout)["rows"]}
    assert (result.exit_code, states["Plugins"]) == (0, "warn")


def test_claude_code_is_not_started_before_its_first_run(
    workspace: Path,
    tmp_path: Path,
    git_fake: GitFake,
    doctor: Callable[..., tuple[int, list[dict[str, str]]]],
) -> None:
    """Its first run writes its state file, and this command writes no file."""
    _turn_on_plugin(workspace)
    (tmp_path / "home" / ".claude.json").unlink()

    code, rows = doctor()

    assert (code, [row["name"] for row in rows]) == (1, ["Plugins"])
    assert [call for call in git_fake.calls if call.argv[0] == "claude"] == []


@pytest.mark.parametrize("text", ["{", "[]"], ids=["no JSON", "no object"])
def test_project_settings_that_do_not_parse_fail(
    workspace: Path, doctor: Callable[..., tuple[int, list[dict[str, str]]]], text: str
) -> None:
    """Claude Code then turns on no plugin."""
    _turn_on_plugin(workspace)
    (workspace / ".claude" / "settings.json").write_text(text, encoding="utf-8")

    code, rows = doctor()

    assert (code, [row["name"] for row in rows]) == (1, ["Plugins"])


def test_a_claude_code_that_gives_no_list_fails(
    workspace: Path, git_fake: GitFake, doctor: Callable[..., tuple[int, list[dict[str, str]]]]
) -> None:
    """The fix is the check that Claude Code has of its own installation."""
    _turn_on_plugin(workspace)
    git_fake.answer(["claude", "plugin", "list"], ProcessAnswer(stdout="not JSON"))

    code, rows = doctor()

    assert (code, [row["fix"] for row in rows]) == (1, ["claude doctor"])


def test_a_hook_configuration_that_does_not_parse_fails(
    workspace: Path, doctor: Callable[..., tuple[int, list[dict[str, str]]]]
) -> None:
    """The other rows stay, so one broken clone does not hide the state of the rest."""
    make_clone(workspace, "my-org/app", hook_config="repos: [\n")

    code, rows = doctor()

    assert (code, [row["name"] for row in rows]) == (1, ["Git hooks"])


def test_the_command_writes_no_file(
    workspace: Path, tmp_path: Path, git_fake: GitFake, doctor: Callable[..., Any]
) -> None:
    """The workspace, the settings, the hooks and the home folder stay as they are."""
    _python_clone(workspace, git_fake)
    _turn_on_plugin(workspace)
    folders = (workspace, tmp_path / "home", tmp_path / ".test_config")

    def files() -> dict[Path, tuple[bytes, int]]:
        return {
            path: (path.read_bytes(), path.stat().st_mtime_ns)
            for folder in folders
            for path in folder.rglob("*")
            if path.is_file()
        }

    before = files()
    doctor()

    assert files() == before


def test_a_dry_run_starts_no_program(
    cli: Callable[..., Any], workspace: Path, git_fake: GitFake
) -> None:
    """The plan names each program that the checks ask."""
    _python_clone(workspace, git_fake)

    result = cli("devcontainer", "doctor", "--workspace", str(workspace), "--dry-run", "--json")

    planned = {request["method"] for request in json.loads(result.stdout)["requests"]}
    assert (result.exit_code, planned) == (0, {"uv", "claude", "gh", "kubectl"})
    assert git_fake.calls == []


@pytest.mark.parametrize("missing", [True, False])
def test_a_container_start_names_the_command_when_something_is_missing(
    cli: Callable[..., Any], workspace: Path, git_fake: GitFake, missing: bool
) -> None:
    """The start prints one line, and reads no credential: the keyring is locked at a start. The
    settings of the workspace turn on no plugin, so only the clone can need something."""
    settings = workspace / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text("{}\n", encoding="utf-8")
    clone = _python_clone(workspace, git_fake)
    add_hooks(clone, "pre-commit", "commit-msg", "pre-push")
    if not missing:
        (clone / ".venv").mkdir()

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    named = [line for line in result.output.splitlines() if "devops devcontainer doctor" in line]
    assert (result.exit_code, len(named)) == (0, 1 if missing else 0)
