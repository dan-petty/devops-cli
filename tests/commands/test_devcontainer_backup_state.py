"""Tests for `devops devcontainer backup-state` and `restore-state`, and for the daily backup of a
container start (#11581)."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.core.process import DefaultProcessRunner, reset_process_runner, set_process_runner
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessCall, ProcessFake
from tests.support.fakes.restic import RECORD, ResticFake, placeholders

PASSWORD = "correct-horse-battery"
ACCESS_KEY_ID = "test-access-key-id"
SECRET_ACCESS_KEY = "test-secret-access-key"
OLD = "/workspaces/app"
NOTES = ".claude/projects/-workspaces-app/memory/MEMORY.md"


def _use_home(folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(folder / "data"))
    return folder


@pytest.fixture
def workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
) -> Path:
    """A workspace folder in no git repository, a home folder with a note, and a repository in the
    settings with its password in the keyring."""
    for name in ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEVOPS_MINIKUBE_AUTOSTART", "false")
    note = _use_home(tmp_path / "home", monkeypatch) / NOTES
    note.parent.mkdir(parents=True)
    note.write_text("a note\n", encoding="utf-8")
    config(devcontainer={"backup_repository": str(tmp_path / "repository")})
    keyring_store.values["devcontainer_backup_password"] = PASSWORD
    folder = tmp_path / "workspace"
    folder.mkdir()
    (folder / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
    return folder


@pytest.fixture
def login_keyring(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A login keyring and its session bus, with the workspace as the current folder."""
    keyring = Path.home() / ".local/share/keyrings/login.keyring"
    keyring.parent.mkdir(parents=True)
    keyring.write_bytes(b"GnomeKeyring\n")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={workspace / 'bus'}")
    monkeypatch.chdir(workspace)


def _daily_starts(process_fake: ProcessFake) -> list[ProcessCall]:
    return [call for call in process_fake.calls if call.detached and "backup-state" in call.argv]


def test_a_backup_restores_to_a_new_workstation(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    workspace: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = cli("devcontainer", "backup-state", "--init", "--workspace", str(workspace))
    home = _use_home(tmp_path / "new-home", monkeypatch)
    new, checkout = tmp_path / "new", tmp_path / "new" / "app"
    checkout.mkdir(parents=True)

    restored = cli(
        *("devcontainer", "restore-state", "--workspace", str(new)),
        *("--map", f"{OLD}={checkout}"),
    )

    assert (made.exit_code, restored.exit_code) == (0, 0), made.output + restored.output
    notes = [path.read_text(encoding="utf-8") for path in home.rglob("MEMORY.md")]
    assert notes == ["a note\n"]
    assert next(home.rglob("MEMORY.md")).parent.parent.name.endswith("-new-app")
    assert (new / "AGENTS.md").read_text(encoding="utf-8") == "# Rules\n"


def test_only_the_environment_of_restic_holds_the_credentials(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    tracer: Any,
    restic_fake: ResticFake,
    workspace: Path,
    keyring_store: FakeKeyring,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from devops_cli.telemetry.tracer import get_recent_spans

    repository = "s3:https://s3.example.com/agent-state"
    config(devcontainer={"backup_repository": repository})
    keyring_store.values["devcontainer_backup_access_key_id"] = ACCESS_KEY_ID
    keyring_store.values["devcontainer_backup_secret_access_key"] = SECRET_ACCESS_KEY

    result = cli("devcontainer", "backup-state", "--init", "--workspace", str(workspace))

    assert result.exit_code == 0, result.output
    assert [call.env for call in restic_fake.calls] == [
        {
            "RESTIC_REPOSITORY": repository,
            "RESTIC_PASSWORD": PASSWORD,
            "AWS_ACCESS_KEY_ID": ACCESS_KEY_ID,
            "AWS_SECRET_ACCESS_KEY": SECRET_ACCESS_KEY,
        }
    ] * 2
    spans = get_recent_spans()
    assert spans
    seen = f"{[call.argv for call in restic_fake.calls]}{result.output}{caplog.text}{spans}"
    assert [value for value in (PASSWORD, ACCESS_KEY_ID, SECRET_ACCESS_KEY) if value in seen] == []


def test_a_missing_credential_names_its_key_and_starts_no_restic(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    restic_fake: ResticFake,
    workspace: Path,
) -> None:
    config(devcontainer={"backup_repository": "s3:https://s3.example.com/agent-state"})

    result = cli("devcontainer", "backup-state", "--workspace", str(workspace))

    assert (result.exit_code, restic_fake.calls) == (1, [])
    message = " ".join(result.output.split())
    assert "devcontainer.backup_access_key_id, devcontainer.backup_secret_access_key" in message
    assert "unlock-keyring" in message


def test_a_workstation_with_no_restic_gets_an_install_hint(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name, *_args, **_kwargs: None)

    result = cli("devcontainer", "backup-state", "--workspace", str(workspace))

    assert (result.exit_code, restic_fake.calls) == (1, [])
    assert "Required dependency 'restic' is not installed" in result.output


@pytest.mark.parametrize(
    ("password", "said"),
    [(PASSWORD, "backup-state --init"), ("another", "wrong password or no key found")],
)
def test_a_failed_backup_says_why(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    workspace: Path,
    keyring_store: FakeKeyring,
    password: str,
    said: str,
) -> None:
    if password != PASSWORD:
        assert cli("devcontainer", "backup-state", "--init", "-w", str(workspace)).exit_code == 0
        keyring_store.values["devcontainer_backup_password"] = password

    result = cli("devcontainer", "backup-state", "--workspace", str(workspace))

    assert result.exit_code == 1
    assert said in " ".join(result.output.split())


def test_a_dry_run_starts_no_restic_and_shows_no_credential(
    cli: Callable[..., Any], restic_fake: ResticFake, workspace: Path, keyring_store: FakeKeyring
) -> None:
    results = [
        cli("devcontainer", command, "--workspace", str(workspace), "--dry-run", "--json")
        for command in ("backup-state", "restore-state")
    ]

    plans = [json.loads(result.output)["requests"] for result in results]
    assert [[plan["target"] for plan in plan_] for plan_ in plans] == [["init", "backup"], ["dump"]]
    assert (restic_fake.calls, keyring_store.secret_reads()) == ([], set())
    assert list(Path.home().glob("data/agent-state-backup*")) == []


def test_a_start_does_nothing_without_a_repository(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    process_fake: ProcessFake,
    workspace: Path,
) -> None:
    config(devcontainer={"backup_repository": None})

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (result.exit_code, _daily_starts(process_fake)) == (0, [])
    assert "backup" not in result.output


@pytest.mark.usefixtures("login_keyring")
def test_a_start_leaves_the_first_backup_to_a_person(
    cli: Callable[..., Any], process_fake: ProcessFake, workspace: Path
) -> None:
    """The backup of a new workstation would hide the snapshot that a restore reads."""
    result = cli("devcontainer", "post-start", "--workspace", str(workspace))
    unlocked = cli("devcontainer", "unlock-keyring")

    assert (result.exit_code, unlocked.exit_code) == (0, 0), unlocked.output
    assert _daily_starts(process_fake) == []
    assert result.output.count("Warning: The agent state has no backup") == 1


def test_a_start_with_a_new_home_folder_makes_no_backup(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    process_fake: ProcessFake,
    workspace: Path,
    clock: ClockFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The home volume is lost and the workspace folder stays."""
    assert cli("devcontainer", "backup-state", "--init", "-w", str(workspace)).exit_code == 0
    clock.move_to(datetime.now(UTC) + timedelta(days=2))
    _use_home(tmp_path / "new-home", monkeypatch)

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (result.exit_code, _daily_starts(process_fake)) == (0, [])
    assert result.output.count("Warning: The agent state has no backup") == 1


def test_a_daily_backup_stops_when_files_of_the_last_one_are_gone(
    cli: Callable[..., Any], restic_fake: ResticFake, workspace: Path, clock: ClockFake
) -> None:
    """The workspace folder is lost and the home folder stays. A person can go on without the
    files."""
    settings = workspace / "config.yaml"
    settings.write_text("output:\n  color: false\n", encoding="utf-8")
    backup = ("devcontainer", "backup-state", "-w", str(workspace))
    assert cli(*backup, "--init").exit_code == 0
    clock.move_to(datetime.now(UTC) + timedelta(days=2))
    settings.unlink()

    daily = cli(*backup, "--daily")
    snapshots = len(restic_fake.snapshots)
    started = cli("devcontainer", "post-start", "--workspace", str(workspace))
    by_hand = cli(*backup)

    assert (daily.exit_code, snapshots, by_hand.exit_code) == (1, 1, 0)
    warning = " ".join(started.output.split())
    assert "The newest snapshot holds workspace/config.yaml, and a new one would not" in warning
    assert len(restic_fake.snapshots) == 2


def test_the_backup_of_another_workspace_is_not_the_last_one_of_this(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    process_fake: ProcessFake,
    workspace: Path,
    clock: ClockFake,
    tmp_path: Path,
) -> None:
    other = tmp_path / "other"
    other.mkdir()
    assert cli("devcontainer", "backup-state", "--init", "-w", str(workspace)).exit_code == 0
    clock.move_to(datetime.now(UTC) + timedelta(days=2))
    assert cli("devcontainer", "backup-state", "-w", str(other)).exit_code == 0

    cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert len(_daily_starts(process_fake)) == 1


def test_a_start_makes_one_backup_a_day(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    process_fake: ProcessFake,
    workspace: Path,
    clock: ClockFake,
) -> None:
    start = ("devcontainer", "post-start", "--workspace", str(workspace))
    assert cli("devcontainer", "backup-state", "--init", "-w", str(workspace)).exit_code == 0
    cli(*start)
    on_the_same_day = len(_daily_starts(process_fake))
    clock.move_to(datetime.now(UTC) + timedelta(days=1, minutes=1))

    result = cli(*start)
    [child] = _daily_starts(process_fake)
    daily = child.argv[child.argv.index("devcontainer") :]
    runs = [cli(*daily).exit_code for _ in range(2)]
    cli(*start)

    assert (on_the_same_day, runs, len(restic_fake.snapshots)) == (0, [0, 0], 2)
    assert "Started a backup of the agent state" in result.output
    assert len(_daily_starts(process_fake)) == 1


@pytest.mark.parametrize(
    ("stop", "said"),
    [
        (subprocess.TimeoutExpired("restic", 300), "gave no answer in 300 seconds"),
        (KeyboardInterrupt(), "did not end"),
    ],
)
def test_a_start_gives_one_warning_for_the_last_failed_backup(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    process_fake: ProcessFake,
    workspace: Path,
    clock: ClockFake,
    stop: BaseException,
    said: str,
) -> None:
    """A store that does not answer, and a container that stops before the backup ends."""
    assert cli("devcontainer", "backup-state", "--init", "-w", str(workspace)).exit_code == 0
    clock.move_to(datetime.now(UTC) + timedelta(days=2))
    restic_fake.stop = stop
    assert cli("devcontainer", "backup-state", "--daily", "-w", str(workspace)).exit_code != 0

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (result.exit_code, len(_daily_starts(process_fake))) == (0, 1)
    assert result.output.count("Warning: The last backup of the agent state failed") == 1
    assert said in " ".join(result.output.split())


@pytest.mark.usefixtures("login_keyring")
def test_a_due_backup_waits_for_the_keyring(
    cli: Callable[..., Any],
    restic_fake: ResticFake,
    process_fake: ProcessFake,
    workspace: Path,
    clock: ClockFake,
    keyring_store: FakeKeyring,
) -> None:
    """A new container starts with a locked keyring, which gives no password."""
    assert cli("devcontainer", "backup-state", "--init", "-w", str(workspace)).exit_code == 0
    clock.move_to(datetime.now(UTC) + timedelta(days=2))
    keyring_store.locked = True
    started = cli("devcontainer", "post-start", "--workspace", str(workspace))
    waiting = len(_daily_starts(process_fake))
    keyring_store.locked = False

    unlocked = cli("devcontainer", "unlock-keyring")

    assert (started.exit_code, waiting, unlocked.exit_code) == (0, 0, 0), unlocked.output
    assert "starts after `devops devcontainer unlock-keyring`" in started.output
    assert len(_daily_starts(process_fake)) == 1


class _Recorder(DefaultProcessRunner):
    """The real process runner, with a record of each restic run."""

    def __init__(self, repository: Path) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.name = ""
        self._repository = str(repository)

    def run(self, cmd: Any, **options: Any) -> subprocess.CompletedProcess[str]:
        result = super().run(cmd, **options)
        if cmd[0] == "restic":
            stderr = result.stderr.decode() if result.returncode else ""  # type: ignore[attr-defined]
            self.runs[cmd[1] + self.name] = {
                "argv": placeholders(cmd),
                "returncode": result.returncode,
                "stderr": stderr.replace(self._repository, "{repository}"),
            }
        return result


@pytest.mark.record
@pytest.mark.live("restic")
def test_the_record_is_what_restic_answers(
    cli: Callable[..., Any], workspace: Path, tmp_path: Path, keyring_store: FakeKeyring
) -> None:
    """The contract of `ResticFake`: a backup and a restore with restic and a local repository."""
    recorder = _Recorder(tmp_path / "repository")
    set_process_runner(recorder)
    exits = []
    try:
        for recorder.name, password, options in (
            (" without a repository", PASSWORD, []),
            ("", PASSWORD, ["--init"]),
            (" with a wrong password", "another", []),
        ):
            keyring_store.values["devcontainer_backup_password"] = password
            for command in (["backup-state", *options], ["restore-state"]):
                result = cli("devcontainer", *command, "--workspace", str(workspace))
                exits.append(result.exit_code)
    finally:
        reset_process_runner()

    assert exits == [1, 1, 0, 0, 1, 1]
    if not RECORD.exists():
        RECORD.write_text(json.dumps(recorder.runs, indent=1) + "\n", encoding="utf-8")
    assert json.loads(RECORD.read_text(encoding="utf-8")) == recorder.runs
