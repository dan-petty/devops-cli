"""Tests for devops repos remotes command (#1090)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

import httpx2
import pytest

from devops_cli.config.settings import load_settings, save_settings
from devops_cli.http.entry import install_transport, remove_transport
from tests.support.fakes.git import GitFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer
from tests.support.gitea_clone import HELPER_KEY, HELPER_PAIR, SHA_A, SHA_B, ScriptedClone


@pytest.fixture(autouse=True)
def cleanup_transport() -> Any:
    yield
    remove_transport()


def _setup_config(
    keyring_store: FakeKeyring,
    url: str = "https://git.example.com",
    username: str = "alice",
    branches: tuple[str, ...] = ("main",),
) -> None:
    keyring_store.set_password("devops-cli", "gitea_token", "test-token")
    settings = load_settings()
    settings.gitea.url = url
    settings.gitea.username = username
    settings.gitea.github_branches = list(branches)
    save_settings(settings, keys=("gitea.url", "gitea.username", "gitea.github_branches"))


def test_remotes_exits_when_gitea_url_unset(
    cli: Callable[..., Any], isolate_devops_cli_config: Path
) -> None:
    """remotes exits 1 and names 'devops repos gitea connect' when gitea.url is not configured."""
    result = cli("repos", "remotes")
    assert result.exit_code != 0
    assert "devops repos gitea connect" in result.output


def test_remotes_dry_run_makes_only_get_calls(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """remotes --dry-run makes only GET requests and runs no push."""
    _setup_config(keyring_store)

    clone_dir = tmp_path / "repos" / "testorg" / "testrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    requests_made: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests_made.append(request)
        url_str = str(request.url)
        if "/api/v1/user" in url_str:
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if "/api/v1/orgs/testorg" in url_str:
            return httpx2.Response(200, json={"id": 10, "name": "testorg"})
        if "/api/v1/repos/testorg/testrepo/branch_protections" in url_str:
            return httpx2.Response(200, json=[])
        if "/api/v1/repos/testorg/testrepo" in url_str:
            return httpx2.Response(
                200, json={"id": 100, "name": "testrepo", "private": True, "default_branch": "main"}
            )
        return httpx2.Response(404)

    install_transport(lambda level: httpx2.MockTransport(handler))

    git_fake.answer(
        ["git", "-C", str(clone_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote", "-v"],
        ProcessAnswer(stdout="origin https://github.com/testorg/testrepo.git (fetch)\n"),
    )

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"), "--dry-run")
    assert result.exit_code == 0
    assert all(r.method == "GET" for r in requests_made)
    # Ensure no git push was called
    assert not any("push" in call.argv for call in git_fake.calls)


def test_remotes_creates_and_seeds(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """remotes creates missing repo, adds branch protection, sets remote and seeds main."""
    _setup_config(keyring_store)

    clone_dir = tmp_path / "repos" / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    post_calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        if request.method == "POST":
            post_calls.append(url_str)
        if "/branch_protections" in url_str and request.method == "GET":
            return httpx2.Response(200, json=[])
        if "/branch_protections" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"rule_name": "main", "enable_push": True, "enable_force_push": False}
            )
        if "/api/v1/user" in url_str and request.method == "GET":
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if "/api/v1/orgs/myorg/repos" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"id": 100, "name": "myrepo", "private": True, "default_branch": "main"}
            )
        if "/api/v1/orgs/myorg" in url_str and request.method == "GET":
            return httpx2.Response(404, json={"message": "Not found"})
        if "/api/v1/orgs" in url_str and request.method == "POST":
            return httpx2.Response(201, json={"id": 10, "name": "myorg", "visibility": "private"})
        if "/api/v1/repos/myorg/myrepo" in url_str and request.method == "GET":
            return httpx2.Response(404, json={"message": "Not found"})
        return httpx2.Response(200)

    install_transport(lambda level: httpx2.MockTransport(handler))

    clone = ScriptedClone(
        git_fake, clone_dir, origin_url="https://github.com/myorg/myrepo.git"
    ).install()

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))
    assert result.exit_code == 0
    assert any("/api/v1/orgs" in call for call in post_calls)
    assert any("/api/v1/orgs/myorg/repos" in call for call in post_calls)
    assert any("/branch_protections" in call for call in post_calls)
    assert clone.pushes == [("refs/remotes/origin/main:refs/heads/main",)]
    assert clone.gitea_remote == "https://git.example.com/myorg/myrepo.git"
    assert clone.config[HELPER_KEY] == HELPER_PAIR


def test_remotes_user_namespace_when_owner_matches_login(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """remotes creates under user namespace when owner equals login and makes no org calls."""
    _setup_config(keyring_store, username="alice")

    clone_dir = tmp_path / "repos" / "alice" / "userrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    post_calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        if request.method == "POST":
            post_calls.append(url_str)
        if "/branch_protections" in url_str and request.method == "GET":
            return httpx2.Response(200, json=[])
        if "/branch_protections" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"rule_name": "main", "enable_push": True, "enable_force_push": False}
            )
        if "/api/v1/user/repos" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"id": 100, "name": "userrepo", "private": True, "default_branch": "main"}
            )
        if "/api/v1/user" in url_str and request.method == "GET":
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if "/api/v1/repos/alice/userrepo" in url_str and request.method == "GET":
            return httpx2.Response(404, json={"message": "Not found"})
        return httpx2.Response(200)

    install_transport(lambda level: httpx2.MockTransport(handler))

    ScriptedClone(git_fake, clone_dir, origin_url="https://github.com/alice/userrepo.git").install()

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))
    assert result.exit_code == 0
    assert any("/api/v1/user/repos" in call for call in post_calls)
    assert not any("/api/v1/orgs" in call for call in post_calls)


def test_remotes_skips_standalone_clones(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """remotes skips repos/_standalone/* clones with a note."""
    _setup_config(keyring_store)

    standalone_dir = tmp_path / "repos" / "_standalone" / "mytool"
    standalone_dir.mkdir(parents=True)
    (standalone_dir / ".git").mkdir()

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))
    assert result.exit_code == 0
    assert "standalone" in result.output.lower() or "skip" in result.output.lower()


def test_remotes_adds_path_to_extra_checkouts(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """remotes --path records path once in gitea.extra_checkouts."""
    _setup_config(keyring_store)

    extra_dir = tmp_path / "extra_repo"
    extra_dir.mkdir(parents=True)
    (extra_dir / ".git").mkdir()

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        if "/api/v1/user" in url_str:
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if "/api/v1/orgs/" in url_str and request.method == "GET":
            return httpx2.Response(200, json={"id": 10, "name": "myorg"})
        if "/branch_protections" in url_str and request.method == "GET":
            return httpx2.Response(
                200, json=[{"rule_name": "main", "enable_push": True, "enable_force_push": False}]
            )
        if "/api/v1/repos/" in url_str and request.method == "GET":
            return httpx2.Response(
                200, json={"id": 1, "name": "extra_repo", "private": True, "default_branch": "main"}
            )
        return httpx2.Response(200)

    install_transport(lambda level: httpx2.MockTransport(handler))

    git_fake.answer(
        ["git", "remote", "get-url", "origin"],
        ProcessAnswer(stdout="https://github.com/myorg/extra_repo.git\n"),
    )
    ScriptedClone(
        git_fake,
        extra_dir,
        origin_url="https://github.com/myorg/extra_repo.git",
        gitea_remote="https://git.example.com/myorg/extra_repo.git",
        gitea_heads={"main": SHA_A},
    ).install()

    result = cli(
        "repos", "remotes", "--base-dir", str(tmp_path / "repos"), "--path", str(extra_dir)
    )
    assert result.exit_code == 0

    settings = load_settings()
    assert str(extra_dir.resolve()) in settings.gitea.extra_checkouts


def test_remotes_exits_when_token_unset(
    cli: Callable[..., Any], isolate_devops_cli_config: Path, keyring_store: FakeKeyring
) -> None:
    """remotes exits 1 and names 'devops config set gitea.token' when token is unset."""
    settings = load_settings()
    settings.gitea.url = "https://git.example.com"
    save_settings(settings, keys=("gitea.url",))

    result = cli("repos", "remotes")
    assert result.exit_code != 0
    assert "gitea.token" in result.output


def test_remotes_updates_remote_url_when_changed(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """remotes runs 'git remote set-url gitea' when the URL changes."""
    _setup_config(keyring_store)

    clone_dir = tmp_path / "repos" / "testorg" / "testrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        if "/api/v1/user" in url_str:
            return httpx2.Response(200, json={"id": 1, "login": "testorg", "username": "testorg"})
        if "/branch_protections" in url_str and request.method == "GET":
            return httpx2.Response(200, json=[])
        if "/branch_protections" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"rule_name": "main", "enable_push": True, "enable_force_push": False}
            )
        if "/api/v1/repos/testorg/testrepo" in url_str:
            return httpx2.Response(
                200, json={"id": 1, "name": "testrepo", "default_branch": "main"}
            )
        return httpx2.Response(200, json={})

    install_transport(lambda level: httpx2.MockTransport(handler))

    clone = ScriptedClone(
        git_fake,
        clone_dir,
        origin_url="https://github.com/testorg/testrepo.git",
        gitea_remote="https://old.example.com/testorg/testrepo.git",
        config={"credential.https://old.example.com.helper": list(HELPER_PAIR)},
    ).install()

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))
    assert result.exit_code == 0
    assert any("set-url" in call.argv for call in git_fake.calls)
    assert clone.gitea_remote == "https://git.example.com/testorg/testrepo.git"


def test_remotes_helper_functions(tmp_path: Path, git_fake: GitFake) -> None:
    """Test resolution helpers and edge cases."""
    from devops_cli.gitea.remotes import (
        extract_branch_name_from_porcelain,
        read_default_branch,
        resolve_repo_owner_name,
    )

    # resolve_repo_owner_name with no slash origin
    standalone = tmp_path / "simple-repo"
    standalone.mkdir()
    git_fake.answer(
        ["git", "-C", str(standalone), "remote", "get-url", "origin"],
        ProcessAnswer(stdout="simple-repo.git\n"),
    )
    owner, name = resolve_repo_owner_name(standalone, tmp_path / "other")
    assert (owner, name) == ("unknown", "simple-repo")

    # read_default_branch fallback
    git_fake.answer(
        ["git", "-C", str(standalone), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(returncode=1, stdout=""),
    )
    assert read_default_branch(standalone) == "main"

    # extract_branch_name_from_porcelain with spaces and fallback
    b1 = extract_branch_name_from_porcelain("* refs/heads/feature:refs/heads/feature", ["main"])
    assert b1 == "feature"
    b2 = extract_branch_name_from_porcelain("malformed-line", ["fallback-branch"])
    assert b2 == "fallback-branch"


# --- a second run, the seed and the helper entries (#1090) ---------------------------------------

# A pre-push hook writes to standard output. Git writes its own errors to standard error.
HOOK_STDOUT = (
    "ansible-lint..................................................................Failed\n"
    "- hook id: ansible-lint\n"
    "- exit code: 2\n"
    "make: *** [Makefile:46: ansible-lint] Error 1\n"
)
HOOK_STDERR = "error: failed to push some refs to 'https://git.example.com/myorg/myrepo.git'\n"
REFUSED_STDERR = (
    "remote: Gitea: protected branch\n"
    "To https://git.example.com/myorg/myrepo.git\n"
    " ! [remote rejected] main -> main (pre-receive hook declined)\n"
    "error: failed to push some refs to 'https://git.example.com/myorg/myrepo.git'\n"
)
UNREACHABLE_STDERR = (
    "fatal: unable to access 'https://git.example.com/myorg/myrepo.git/': could not resolve host\n"
)
NO_SOURCE_STDERR = (
    "error: src refspec refs/remotes/origin/main does not match any\n"
    "error: failed to push some refs to 'https://git.example.com/myorg/myrepo.git'\n"
)


class _FakeGitea:
    """Gitea for the repositories of the org `myorg`. A GET tells what exists. A POST makes it."""

    owner = "myorg"
    repo_json: ClassVar[dict[str, Any]] = {"id": 1, "private": True, "default_branch": "main"}

    def __init__(self, calls: list[tuple[str, str]], names: tuple[str, ...]) -> None:
        self.calls = calls
        self.names = names
        self.org_made = False
        self.repos_made: set[str] = set()
        self.rules: dict[str, list[dict[str, Any]]] = {name: [] for name in names}

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        self.calls.append((request.method, path))
        parts = path.removeprefix("/api/v1/").split("/")
        if path == "/api/v1/user":
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if parts[0] == "orgs":
            return self._org(request, parts)
        if parts[:2] == ["repos", self.owner] and parts[2] in self.names:
            return self._repo(request, parts)
        return httpx2.Response(404, json={"message": "Not found"})

    def _org(self, request: httpx2.Request, parts: list[str]) -> httpx2.Response:
        if parts == ["orgs"]:
            self.org_made = True
            return httpx2.Response(
                201, json={"id": 10, "name": self.owner, "visibility": "private"}
            )
        if parts[2:] == ["repos"]:
            self.repos_made.add(json.loads(request.content)["name"])
            return httpx2.Response(201, json={**self.repo_json, "name": "made"})
        if self.org_made:
            return httpx2.Response(200, json={"id": 10, "name": self.owner})
        return httpx2.Response(404, json={"message": "Not found"})

    def _repo(self, request: httpx2.Request, parts: list[str]) -> httpx2.Response:
        name = parts[2]
        if parts[3:] == ["branch_protections"]:
            if request.method == "POST":
                self.rules[name].append({"rule_name": json.loads(request.content)["rule_name"]})
                return httpx2.Response(201, json=self.rules[name][-1])
            return httpx2.Response(200, json=self.rules[name])
        if name in self.repos_made:
            return httpx2.Response(200, json={**self.repo_json, "name": name})
        return httpx2.Response(404, json={"message": "Not found"})


def _gitea_api(calls: list[tuple[str, str]], names: tuple[str, ...] = ("myrepo",)) -> None:
    gitea = _FakeGitea(calls, names)
    install_transport(lambda level: httpx2.MockTransport(gitea))


def _new_clone(tmp_path: Path, org: str = "myorg", name: str = "myrepo") -> Path:
    clone_dir = tmp_path / "repos" / org / name
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()
    return clone_dir


def _seeded_cell(output: str, label: str) -> str:
    """The text of the `seeded` column in the table row of one clone."""
    row = re.search(rf"^\s*{re.escape(label)}\s{{2,}}.*$", output, re.MULTILINE)
    assert row, f"no table row for {label} in:\n{output}"
    return re.split(r"\s{2,}", row.group(0).strip())[-1]


def test_remotes_second_run_keeps_one_helper_pair_and_pushes_nothing(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A second run keeps one pair of helper entries, makes only GET calls and starts no push."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    # An older run left two pairs. The first run of this code repairs them.
    clone = ScriptedClone(
        git_fake, clone_dir, config={HELPER_KEY: [*HELPER_PAIR, *HELPER_PAIR]}
    ).install()
    calls: list[tuple[str, str]] = []
    _gitea_api(calls)

    first = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))
    assert first.exit_code == 0
    assert clone.config[HELPER_KEY] == HELPER_PAIR
    assert len(clone.pushes) == 1

    calls.clear()
    second = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))
    assert second.exit_code == 0
    assert clone.config[HELPER_KEY] == HELPER_PAIR
    assert {method for method, _ in calls} == {"GET"}
    assert len(clone.pushes) == 1
    assert _seeded_cell(first.output, "myorg/myrepo") == "yes"
    assert _seeded_cell(second.output, "myorg/myrepo") == "current"


@pytest.mark.parametrize(
    ("stdout", "stderr", "hook_failed", "last_stdout_line"),
    [
        pytest.param(HOOK_STDOUT, HOOK_STDERR, True, "- exit code: 2", id="pre-push-hook-failed"),
        pytest.param("", REFUSED_STDERR, False, "protected branch", id="gitea-refused"),
        pytest.param("", UNREACHABLE_STDERR, False, "could not resolve", id="unreachable"),
        pytest.param("", NO_SOURCE_STDERR, False, "src refspec", id="no-source-ref"),
    ],
)
def test_remotes_failed_seed_exits_1_with_cause(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    stdout: str,
    stderr: str,
    hook_failed: bool,
    last_stdout_line: str,
) -> None:
    """A failed seed shows failed in the table, prints the git output and exits 1."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        push_failure=ProcessAnswer(returncode=1, stdout=stdout, stderr=stderr),
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 1
    assert len(clone.pushes) == 1
    assert _seeded_cell(result.output, "myorg/myrepo") == "failed"
    assert last_stdout_line in result.output
    assert "failed to push some refs" in result.output or "fatal:" in result.output
    assert ("a git hook of the clone failed" in result.output) is hook_failed
    assert ("git push to gitea failed" in result.output) is not hook_failed


def test_remotes_failed_seed_prints_only_the_last_lines(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """The message holds the last lines of the git output, not the whole output of a long hook."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    noise = "".join(f"hook line {n:02d}\n" for n in range(1, 31))
    ScriptedClone(
        git_fake,
        clone_dir,
        push_failure=ProcessAnswer(
            returncode=1, stdout=noise, stderr="error: failed to push some refs to 'x'\n"
        ),
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 1
    assert "hook line 30" in result.output
    assert "hook line 20" in result.output
    assert "hook line 10" not in result.output


def test_remotes_failed_seed_masks_the_secrets_of_the_git_output(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A URL with a user and a token in the git output shows no token in the message."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    ScriptedClone(
        git_fake,
        clone_dir,
        push_failure=ProcessAnswer(
            returncode=1,
            stdout="",
            stderr=(
                "fatal: unable to access "
                "'https://alice:fake-token-value@git.example.com/myorg/myrepo.git/': "
                "could not resolve host\n"
            ),
        ),
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 1
    assert "could not resolve host" in result.output
    assert "fake-token-value" not in result.output
    assert _seeded_cell(result.output, "myorg/myrepo") == "failed"


@pytest.mark.parametrize(
    ("stdout", "stderr", "bracket_text"),
    [
        pytest.param("", REFUSED_STDERR, "! [remote rejected] main -> main", id="git-status-line"),
        pytest.param(
            "hook: [/usr/bin/foo] failed\n", HOOK_STDERR, "[/usr/bin/foo]", id="closing-tag-text"
        ),
    ],
)
def test_remotes_failed_seed_prints_the_square_brackets_of_the_git_output(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    stdout: str,
    stderr: str,
    bracket_text: str,
) -> None:
    """Text in square brackets is git output, not markup: it prints, and the table still prints."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    ScriptedClone(
        git_fake,
        clone_dir,
        push_failure=ProcessAnswer(returncode=1, stdout=stdout, stderr=stderr),
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 1
    assert bracket_text in result.output
    assert _seeded_cell(result.output, "myorg/myrepo") == "failed"


def test_remotes_failed_seed_does_not_stop_the_other_clones(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """The run goes on with the next clone after a failed seed, and the exit code is 1."""
    _setup_config(keyring_store)
    bad_dir = _new_clone(tmp_path, name="aaa")
    good_dir = _new_clone(tmp_path, name="zzz")
    bad = ScriptedClone(
        git_fake,
        bad_dir,
        origin_url="https://github.com/myorg/aaa.git",
        push_failure=ProcessAnswer(returncode=1, stdout=HOOK_STDOUT, stderr=HOOK_STDERR),
    ).install()
    good = ScriptedClone(
        git_fake, good_dir, origin_url="https://github.com/myorg/zzz.git"
    ).install()
    _gitea_api([], names=("aaa", "zzz"))

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 1
    assert len(bad.pushes) == 1
    assert len(good.pushes) == 1
    assert good.gitea_heads == {"main": SHA_A}


def test_remotes_removes_the_helper_entries_of_the_old_url(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """When the remote URL changes to another address, the old URL loses its helper entries."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    old_key = "credential.https://old.example.com.helper"
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        gitea_remote="https://old.example.com/myorg/myrepo.git",
        gitea_heads={"main": SHA_A},
        config={old_key: list(HELPER_PAIR), "checkout.defaultRemote": ["origin"]},
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert clone.unset_keys == [old_key]
    assert old_key not in clone.config
    assert clone.config[HELPER_KEY] == HELPER_PAIR
    assert clone.config["checkout.defaultRemote"] == ["origin"]


def test_remotes_keeps_the_helper_entries_when_only_the_path_changes(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A new path on the same address leaves the key of the address alone, then sets the pair."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        gitea_remote="https://git.example.com/myorg/renamed.git",
        gitea_heads={"main": SHA_A},
        config={HELPER_KEY: list(HELPER_PAIR)},
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert clone.unset_keys == []
    assert clone.config[HELPER_KEY] == HELPER_PAIR


def test_remotes_old_url_without_entries_is_not_an_error(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """git exits with 5 when the old key is not set. That is not a failure."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        gitea_remote="https://old.example.com/myorg/myrepo.git",
        gitea_heads={"main": SHA_A},
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert clone.unset_keys == ["credential.https://old.example.com.helper"]


OLD_URL = "https://old.example.com/myorg/aaa.git"
OLD_KEY = "credential.https://old.example.com.helper"


@pytest.mark.parametrize("failing_key", [OLD_KEY, "checkout.defaultRemote"])
def test_remotes_failed_git_config_is_an_error_of_that_clone(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    failing_key: str,
) -> None:
    """A git config call that fails ends the work of its clone only.

    The run names the clone and the cause, goes on with the next clone, shows the table and
    exits 1.
    """
    _setup_config(keyring_store)
    bad_dir = _new_clone(tmp_path, name="aaa")
    good_dir = _new_clone(tmp_path, name="zzz")
    bad = ScriptedClone(
        git_fake,
        bad_dir,
        origin_url="https://github.com/myorg/aaa.git",
        gitea_remote=OLD_URL,
        config={OLD_KEY: list(HELPER_PAIR)},
        failing_config_key=failing_key,
    ).install()
    good = ScriptedClone(
        git_fake, good_dir, origin_url="https://github.com/myorg/zzz.git"
    ).install()
    _gitea_api([], names=("aaa", "zzz"))

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 1
    assert "myorg/aaa" in result.output
    assert "git failed with exit code 1" in result.output
    assert "could not lock config file" in result.output
    assert bad.pushes == []
    assert len(good.pushes) == 1
    assert good.gitea_heads == {"main": SHA_A}
    assert _seeded_cell(result.output, "myorg/zzz") == "yes"
    assert _seeded_cell(result.output, "myorg/aaa") == "-"


def test_remotes_retries_the_removal_of_old_entries_after_a_failed_unset(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A failed unset leaves the old URL, so the next run still sees the change and retries."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path, name="aaa")
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        origin_url="https://github.com/myorg/aaa.git",
        gitea_remote=OLD_URL,
        config={OLD_KEY: list(HELPER_PAIR)},
        failing_config_key=OLD_KEY,
    ).install()
    _gitea_api([], names=("aaa",))

    first = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert first.exit_code == 1
    assert clone.gitea_remote == OLD_URL
    assert clone.config[OLD_KEY] == HELPER_PAIR

    clone.failing_config_key = None
    second = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert second.exit_code == 0
    assert clone.gitea_remote == "https://git.example.com/myorg/aaa.git"
    assert OLD_KEY not in clone.config
    assert clone.config[HELPER_KEY] == HELPER_PAIR


def test_remotes_seeds_every_origin_branch_that_matches_the_patterns(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """One push carries the default branch and each origin branch that a pattern matches."""
    _setup_config(keyring_store, branches=("main", "release/*"))
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        origin_branches={"main": SHA_A, "release/1.0": SHA_B, "feature/x": SHA_A},
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert clone.pushes == [
        (
            "refs/remotes/origin/main:refs/heads/main",
            "refs/remotes/origin/release/1.0:refs/heads/release/1.0",
        )
    ]


def test_remotes_pushes_only_the_branches_that_gitea_lacks(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A branch that Gitea holds at the same commit stays out of the push."""
    _setup_config(keyring_store, branches=("main", "release/*"))
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        origin_branches={"main": SHA_A, "release/1.0": SHA_B},
        gitea_heads={"main": SHA_A},
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert clone.pushes == [("refs/remotes/origin/release/1.0:refs/heads/release/1.0",)]


def test_remotes_pushes_when_git_cannot_read_the_gitea_branches(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """When ls-remote fails, the push still runs, so its own error is the one that shows."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        gitea_heads={"main": SHA_A},
        ls_remote_returncode=128,
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert len(clone.pushes) == 1


def test_remotes_dry_run_plans_the_seed_and_writes_nothing(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """--dry-run shows the seed as planned and runs no push and no config write."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(git_fake, clone_dir).install()
    calls: list[tuple[str, str]] = []
    _gitea_api(calls)

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"), "--dry-run")

    assert result.exit_code == 0
    assert _seeded_cell(result.output, "myorg/myrepo") == "planned"
    assert clone.pushes == []
    assert clone.config == {}
    assert {method for method, _ in calls} == {"GET"}


def test_remotes_skips_seed_when_clone_has_no_origin(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A clone with no origin remote shows 'no origin', starts no push, and exits 0 (#9809)."""
    _setup_config(keyring_store)
    clone_dir = _new_clone(tmp_path)
    clone = ScriptedClone(
        git_fake,
        clone_dir,
        origin_url=None,
        origin_branches={},
    ).install()
    _gitea_api([])

    result = cli("repos", "remotes", "--base-dir", str(tmp_path / "repos"))

    assert result.exit_code == 0
    assert _seeded_cell(result.output, "myorg/myrepo") == "no origin"
    assert clone.pushes == []
