"""Tests for devops repos sync and clone integration with Gitea (#1090)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.config.settings import load_settings, save_settings
from devops_cli.gitea.remotes import sync_repo_to_gitea
from devops_cli.http.entry import install_transport, remove_transport
from tests.support.fakes.git import GitFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer
from tests.support.gitea_clone import GITEA_URL, SHA_A, SHA_B, ScriptedClone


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
    settings.gitea.github_branches = branches
    save_settings(settings, keys=("gitea.url", "gitea.username", "gitea.github_branches"))


def _answer_branch_state(
    git_fake: GitFake, clone_dir: Path, *, origin: dict[str, str], gitea: dict[str, str]
) -> None:
    """Answer the reads that decide which branches a sync pushes: the commits of the origin
    branches (`rev-parse`) and the branches that Gitea holds (`ls-remote`)."""
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "rev-parse",
            *[f"refs/remotes/origin/{name}" for name in origin],
        ],
        ProcessAnswer(stdout="".join(f"{sha}\n" for sha in origin.values())),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "ls-remote", "--heads", "gitea"],
        ProcessAnswer(stdout="".join(f"{sha}\trefs/heads/{name}\n" for name, sha in gitea.items())),
    )


def _new_synced_clone(
    tmp_path: Path, git_fake: GitFake, **state: Any
) -> tuple[Path, ScriptedClone]:
    """A clone with both remotes that `repos sync` finds, and the git answers of its sync."""
    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()
    clone = ScriptedClone(
        git_fake, clone_dir, gitea_remote=f"{GITEA_URL}/myorg/myrepo.git", **state
    )
    clone.install()
    for words in (
        ["fetch", "--prune", "origin"],
        ["fetch", "--prune", "gitea"],
        ["pull", "origin", "main"],
    ):
        git_fake.answer(["git", "-C", str(clone_dir), *words], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(stdout="origin\n"),
    )
    return repos_dir, clone


def test_repos_sync_fetches_both_remotes_and_pushes_default_branch(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """repos sync fetches origin and gitea, then pushes main to Gitea."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    # Remotes: origin and gitea
    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"],
        ProcessAnswer(stdout="origin\ngitea\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "origin"], ProcessAnswer())
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(stdout="origin\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "pull", "origin", "main"], ProcessAnswer())

    # Gitea sync steps
    git_fake.answer(
        ["git", "-C", str(clone_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        ProcessAnswer(stdout="HEAD\nmain\n"),
    )
    _answer_branch_state(git_fake, clone_dir, origin={"main": SHA_A}, gitea={})
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
        ],
        ProcessAnswer(stdout="*\trefs/remotes/origin/main:refs/heads/main\t[new branch]\n"),
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))
    assert result.exit_code == 0
    assert "main updated" in result.output
    calls = [call.argv for call in git_fake.calls]
    assert any("fetch" in call and "origin" in call for call in calls)
    assert any("fetch" in call and "gitea" in call for call in calls)
    assert any("push" in call and "--porcelain" in call for call in calls)


def test_repos_sync_no_gitea_flag_skips_push(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """repos sync --no-gitea fetches remotes but skips Gitea push."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"],
        ProcessAnswer(stdout="origin\ngitea\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "origin"], ProcessAnswer())
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(stdout="origin\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "pull", "origin", "main"], ProcessAnswer())

    result = cli("repos", "sync", "--no-gitea", "--base-dir", str(repos_dir))
    assert result.exit_code == 0
    calls = [call.argv for call in git_fake.calls]
    assert not any("push" in call for call in calls)


def test_repos_sync_matches_branch_patterns_and_ignores_iteration_branches(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """sync pushes default branch and matching release/* patterns, ignoring iteration branch and nested release/1/fix."""
    _setup_config(keyring_store, branches=("main", "release/*"))

    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"],
        ProcessAnswer(stdout="origin\ngitea\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "origin"], ProcessAnswer())
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(stdout="origin\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "pull", "origin", "main"], ProcessAnswer())

    git_fake.answer(
        ["git", "-C", str(clone_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    # Origin holds main, release/1.0, release/1/fix (nested, does not match), and topic/feat (iteration branch)
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        ProcessAnswer(stdout="HEAD\nmain\nrelease/1.0\nrelease/1/fix\ntopic/feat\n"),
    )
    _answer_branch_state(
        git_fake,
        clone_dir,
        origin={"main": SHA_A, "release/1.0": SHA_B},
        gitea={},
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
            "refs/remotes/origin/release/1.0:refs/heads/release/1.0",
        ],
        ProcessAnswer(
            stdout="*\trefs/remotes/origin/main:refs/heads/main\t[new branch]\n"
            "*\trefs/remotes/origin/release/1.0:refs/heads/release/1.0\t[new branch]\n"
        ),
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))
    assert result.exit_code == 0
    assert "main updated" in result.output
    assert "release/1.0 updated" in result.output
    calls = [call.argv for call in git_fake.calls]
    push_calls = [call for call in calls if "push" in call]
    assert len(push_calls) == 1
    # Check that release/1/fix and topic/feat are not in refspecs
    refspecs = push_calls[0]
    assert not any("release/1/fix" in arg for arg in refspecs)
    assert not any("topic/feat" in arg for arg in refspecs)


def test_repos_sync_reports_rejected_branch_with_inspect_command(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """sync reports non-fast-forward rejected branch with git log command and exits 1."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"],
        ProcessAnswer(stdout="origin\ngitea\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "origin"], ProcessAnswer())
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(stdout="origin\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "pull", "origin", "main"], ProcessAnswer())

    git_fake.answer(
        ["git", "-C", str(clone_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        ProcessAnswer(stdout="HEAD\nmain\n"),
    )
    _answer_branch_state(git_fake, clone_dir, origin={"main": SHA_A}, gitea={"main": SHA_B})
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
        ],
        ProcessAnswer(
            stdout="!\trefs/remotes/origin/main:refs/heads/main\t[rejected] (non-fast-forward)\n",
            returncode=1,
        ),
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))
    assert result.exit_code == 1
    assert "rejected (non-fast-forward)" in result.output
    assert "git log gitea/main ^origin/main" in result.output


def test_repos_sync_starts_no_push_when_gitea_holds_every_branch(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """Git runs the pre-push hook also when every ref is current, so a second sync starts no push."""
    _setup_config(keyring_store)
    repos_dir, clone = _new_synced_clone(tmp_path, git_fake)

    first = cli("repos", "sync", "--base-dir", str(repos_dir))
    second = cli("repos", "sync", "--base-dir", str(repos_dir))

    assert first.exit_code == 0
    assert "main updated" in first.output
    assert second.exit_code == 0
    assert clone.pushes == [("refs/remotes/origin/main:refs/heads/main",)]
    assert clone.gitea_heads == {"main": SHA_A}


def test_repos_sync_pushes_only_the_branches_gitea_lacks_or_holds_at_another_commit(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A branch at the same commit on Gitea stays out of the push. A branch at another commit goes."""
    _setup_config(keyring_store, branches=("main", "release/*"))
    repos_dir, clone = _new_synced_clone(
        tmp_path,
        git_fake,
        origin_branches={"main": SHA_A, "release/1.0": SHA_B, "release/2.0": SHA_B},
        gitea_heads={"main": SHA_A, "release/1.0": SHA_A},
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))

    assert result.exit_code == 0
    assert clone.pushes == [
        (
            "refs/remotes/origin/release/1.0:refs/heads/release/1.0",
            "refs/remotes/origin/release/2.0:refs/heads/release/2.0",
        )
    ]


def test_a_sync_with_no_configured_pattern_pushes_the_default_branch_and_main(
    isolate_devops_cli_config: Path, git_fake: GitFake, tmp_path: Path
) -> None:
    """A config that names no branch keeps each other branch of GitHub away from Gitea."""
    clone = ScriptedClone(
        git_fake,
        tmp_path,
        default_branch="develop",
        origin_branches={"develop": SHA_A, "main": SHA_B, "topic": SHA_B},
        gitea_remote=f"{GITEA_URL}/myorg/myrepo.git",
    ).install()

    assert sync_repo_to_gitea(tmp_path, "myrepo", load_settings()) is True
    assert clone.gitea_heads == {"develop": SHA_A, "main": SHA_B}


def test_repos_sync_pushes_when_git_cannot_read_the_gitea_branches(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """When ls-remote fails, the push still runs, so its own error is the one that shows."""
    _setup_config(keyring_store)
    repos_dir, clone = _new_synced_clone(
        tmp_path, git_fake, gitea_heads={"main": SHA_A}, ls_remote_returncode=128
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))

    assert result.exit_code == 0
    assert len(clone.pushes) == 1


def test_repos_sync_skips_push_after_failed_fetch(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """When fetch fails, sync reports the error and makes no Gitea push for that clone."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"],
        ProcessAnswer(stdout="origin\ngitea\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "fetch", "--prune", "origin"],
        ProcessAnswer(returncode=128, stderr="fatal: remote error"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"],
        ProcessAnswer(),
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))
    assert result.exit_code == 1
    calls = [call.argv for call in git_fake.calls]
    assert not any("push" in call for call in calls)


def test_repos_clone_runs_gitea_ensure_step(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    known_hosts: Path,
) -> None:
    """repos clone ensures Gitea org, repo, protections, and remote URL when gitea.url is set."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    dest_dir = repos_dir / "myorg" / "newrepo"

    gitea_calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        gitea_calls.append(f"{request.method} {url_str}")
        if "/api/v1/user" in url_str and request.method == "GET":
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if "/api/v1/orgs/myorg" in url_str and request.method == "GET":
            return httpx2.Response(200, json={"id": 10, "name": "myorg"})
        if "/api/v1/repos/myorg/newrepo" in url_str and request.method == "GET":
            return httpx2.Response(404, json={"message": "Not found"})
        if "/api/v1/orgs/myorg/repos" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"id": 100, "name": "newrepo", "private": True, "default_branch": "main"}
            )
        if "/branch_protections" in url_str and request.method == "GET":
            return httpx2.Response(200, json=[])
        if "/branch_protections" in url_str and request.method == "POST":
            return httpx2.Response(
                201, json={"rule_name": "main", "enable_push": True, "enable_force_push": False}
            )
        return httpx2.Response(200)

    install_transport(lambda level: httpx2.MockTransport(handler))

    # Clone git commands
    git_fake.answer(
        ["git", "clone", "--", "https://github.com/myorg/newrepo.git", str(dest_dir)],
        ProcessAnswer(),
    )
    ScriptedClone(git_fake, dest_dir, origin_url="https://github.com/myorg/newrepo.git").install()

    result = cli(
        "repos", "clone", "https://github.com/myorg/newrepo.git", "--base-dir", str(repos_dir)
    )
    assert result.exit_code == 0
    assert any("/api/v1/orgs/myorg/repos" in call for call in gitea_calls)


def _clone_with_failed_seed(
    cli: Callable[..., Any],
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    push_failure: ProcessAnswer,
) -> Any:
    """Run `devops repos clone` for a repository whose seed push fails with `push_failure`."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    dest_dir = repos_dir / "myorg" / "hookrepo"

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        if "/api/v1/user" in url_str:
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        if request.method == "POST" and "/branch_protections" in url_str:
            return httpx2.Response(201, json={"rule_name": "main"})
        if "/branch_protections" in url_str:
            return httpx2.Response(200, json=[{"rule_name": "main"}])
        if "/api/v1/orgs/myorg" in url_str or "/api/v1/repos/myorg/hookrepo" in url_str:
            return httpx2.Response(
                200, json={"id": 10, "name": "myorg", "private": True, "default_branch": "main"}
            )
        return httpx2.Response(404)

    install_transport(lambda level: httpx2.MockTransport(handler))

    git_fake.answer(
        ["git", "clone", "--", "https://github.com/myorg/hookrepo.git", str(dest_dir)],
        ProcessAnswer(),
    )
    ScriptedClone(
        git_fake,
        dest_dir,
        origin_url="https://github.com/myorg/hookrepo.git",
        push_failure=push_failure,
    ).install()

    return cli(
        "repos", "clone", "https://github.com/myorg/hookrepo.git", "--base-dir", str(repos_dir)
    )


def test_repos_clone_failed_seed_warns_and_keeps_clone(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    known_hosts: Path,
) -> None:
    """A seed push that a hook stops gives a warning with the cause, and the clone stays."""
    result = _clone_with_failed_seed(
        cli,
        keyring_store,
        git_fake,
        tmp_path,
        ProcessAnswer(
            returncode=1,
            stdout="ansible-lint....Failed\n- exit code: 2\n",
            stderr="error: failed to push some refs\n",
        ),
    )

    assert result.exit_code == 0
    assert "seed failed, a git hook of the clone failed" in result.output
    assert "- exit code: 2" in result.output


@pytest.mark.parametrize(
    ("stdout", "stderr", "bracket_text"),
    [
        pytest.param(
            "",
            "remote: Gitea: protected branch\n"
            " ! [remote rejected] main -> main (pre-receive hook declined)\n"
            "error: failed to push some refs\n",
            "! [remote rejected] main -> main",
            id="git-status-line",
        ),
        pytest.param(
            "hook: [/usr/bin/foo] failed\n",
            "error: failed to push some refs\n",
            "[/usr/bin/foo]",
            id="closing-tag-text",
        ),
    ],
)
def test_repos_clone_failed_seed_prints_the_square_brackets_of_the_git_output(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    known_hosts: Path,
    stdout: str,
    stderr: str,
    bracket_text: str,
) -> None:
    """Text in square brackets is git output, not markup: the warning prints it, the clone stays."""
    result = _clone_with_failed_seed(
        cli,
        keyring_store,
        git_fake,
        tmp_path,
        ProcessAnswer(returncode=1, stdout=stdout, stderr=stderr),
    )

    assert result.exit_code == 0
    assert "seed failed" in result.output
    assert bracket_text in result.output


def test_repos_clone_gitea_failure_warns_and_keeps_clone(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    known_hosts: Path,
) -> None:
    """When Gitea ensure step fails with GiteaError, clone warns and keeps the clone."""
    _setup_config(keyring_store)

    repos_dir = tmp_path / "repos"
    dest_dir = repos_dir / "myorg" / "failrepo"

    def handler(request: httpx2.Request) -> httpx2.Response:
        url_str = str(request.url)
        if "/api/v1/user" in url_str:
            return httpx2.Response(200, json={"id": 1, "login": "alice", "username": "alice"})
        # 500 error on org
        return httpx2.Response(500, json={"message": "Internal Gitea failure"})

    install_transport(lambda level: httpx2.MockTransport(handler))

    git_fake.answer(
        ["git", "clone", "--", "https://github.com/myorg/failrepo.git", str(dest_dir)],
        ProcessAnswer(),
    )
    git_fake.answer(
        ["git", "-C", str(dest_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )

    result = cli(
        "repos", "clone", "https://github.com/myorg/failrepo.git", "--base-dir", str(repos_dir)
    )
    assert result.exit_code == 0
    assert "Gitea remote setup for failrepo failed" in result.output


def test_repos_clone_skips_gitea_when_token_unset(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
    known_hosts: Path,
) -> None:
    """When gitea.url is set but gitea.token is not, clone warns and skips."""
    settings = load_settings()
    settings.gitea.url = "https://git.example.com"
    save_settings(settings, keys=("gitea.url",))

    repos_dir = tmp_path / "repos"
    dest_dir = repos_dir / "myorg" / "notokenrepo"

    git_fake.answer(
        ["git", "clone", "--", "https://github.com/myorg/notokenrepo.git", str(dest_dir)],
        ProcessAnswer(),
    )
    result = cli(
        "repos", "clone", "https://github.com/myorg/notokenrepo.git", "--base-dir", str(repos_dir)
    )
    assert result.exit_code == 0
    assert "gitea.token is not set" in result.output


def test_sync_repo_to_gitea_direct_unit_cases(tmp_path: Path, git_fake: GitFake) -> None:
    """Direct tests for sync_repo_to_gitea edge branches."""
    repo_dir = tmp_path / "sample"
    repo_dir.mkdir()
    settings = load_settings()

    # 1. No gitea remote present
    git_fake.answer(["git", "-C", str(repo_dir), "remote"], ProcessAnswer(stdout="origin\n"))
    assert sync_repo_to_gitea(repo_dir, "sample", settings) is True

    # 2. Push porcelain output with '=' (up to date) and 'To ...' / 'Done' lines
    settings.gitea.github_branches = ("main",)
    git_fake.answer(["git", "-C", str(repo_dir), "remote"], ProcessAnswer(stdout="origin\ngitea\n"))
    git_fake.answer(
        ["git", "-C", str(repo_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(repo_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        ProcessAnswer(stdout="main\n"),
    )
    git_fake.answer(
        ["git", "-C", str(repo_dir), "rev-parse", "refs/remotes/origin/main"],
        ProcessAnswer(stdout=f"{SHA_A}\n"),
    )
    # git cannot read the branches of Gitea, so the push runs and git reports the branch as current
    git_fake.answer(
        ["git", "-C", str(repo_dir), "ls-remote", "--heads", "gitea"],
        ProcessAnswer(returncode=128, stderr="fatal: unable to access the remote\n"),
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(repo_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
        ],
        ProcessAnswer(
            returncode=0,
            stdout="To https://git.example.com/repo.git\n=\trefs/heads/main:refs/heads/main\t[up to date]\nDone\n",
        ),
    )
    assert sync_repo_to_gitea(repo_dir, "sample", settings) is True

    # 3. Push failed with non-zero exit and no porcelain lines
    git_fake.answer(["git", "-C", str(repo_dir), "remote"], ProcessAnswer(stdout="origin\ngitea\n"))
    git_fake.answer(
        ["git", "-C", str(repo_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(repo_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        ProcessAnswer(stdout="main\n"),
    )
    _answer_branch_state(git_fake, repo_dir, origin={"main": SHA_A}, gitea={})
    git_fake.answer(
        [
            "git",
            "-C",
            str(repo_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
        ],
        ProcessAnswer(returncode=1, stdout="", stderr="fatal: remote repository not found\n"),
    )
    assert sync_repo_to_gitea(repo_dir, "sample", settings) is False


def test_repos_sync_skips_gitea_push_when_clone_has_no_origin(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """repos sync reports 'no origin', starts no Gitea push, and exits 0 when origin is absent (#9809)."""
    _setup_config(keyring_store)
    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "localonly"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(["git", "-C", str(clone_dir), "remote"], ProcessAnswer(stdout="gitea\n"))
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(returncode=1),
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))

    assert result.exit_code == 0
    assert "no origin" in result.output.lower()
    assert not any("push" in call.argv for call in git_fake.calls)


def test_repos_sync_survives_dead_secondary_remote_and_pushes_to_gitea(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A failed fetch on a non-origin remote reports the remote, still fetches origin and pushes to Gitea, and exits 1 (#9809)."""
    _setup_config(keyring_store)
    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"], ProcessAnswer(stdout="advisory\norigin\ngitea\n")
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "fetch", "--prune", "advisory"],
        ProcessAnswer(returncode=128, stderr="ERROR: Repository not found.\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "origin"], ProcessAnswer())
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "branch", "--show-current"], ProcessAnswer(stdout="main\n")
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/main",
        ],
        ProcessAnswer(stdout="\n"),
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "config", "--get", "branch.main.remote"],
        ProcessAnswer(stdout="origin\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "pull", "origin", "main"], ProcessAnswer())
    git_fake.answer(
        ["git", "-C", str(clone_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ProcessAnswer(stdout="origin/main\n"),
    )
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        ProcessAnswer(stdout="main\n"),
    )
    _answer_branch_state(git_fake, clone_dir, origin={"main": SHA_B}, gitea={"main": SHA_A})
    git_fake.answer(
        [
            "git",
            "-C",
            str(clone_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
        ],
        ProcessAnswer(
            stdout="To https://git.example.com/myorg/myrepo.git\n \trefs/remotes/origin/main:refs/heads/main\t[updated]\nDone\n"
        ),
    )

    result = cli("repos", "sync", "--base-dir", str(repos_dir))

    assert result.exit_code == 1
    assert "advisory" in result.output
    assert any(
        call.argv == ("git", "-C", str(clone_dir), "fetch", "--prune", "origin")
        for call in git_fake.calls
    )
    assert any(
        call.argv
        == (
            "git",
            "-C",
            str(clone_dir),
            "push",
            "--porcelain",
            "gitea",
            "refs/remotes/origin/main:refs/heads/main",
        )
        for call in git_fake.calls
    )


def test_repos_sync_skips_gitea_push_when_origin_fetch_fails(
    cli: Callable[..., Any],
    isolate_devops_cli_config: Path,
    keyring_store: FakeKeyring,
    git_fake: GitFake,
    tmp_path: Path,
) -> None:
    """A failed fetch of origin stops the Gitea push because origin/main is stale, while still fetching other remotes (#9809)."""
    _setup_config(keyring_store)
    repos_dir = tmp_path / "repos"
    clone_dir = repos_dir / "myorg" / "myrepo"
    clone_dir.mkdir(parents=True)
    (clone_dir / ".git").mkdir()

    git_fake.answer(
        ["git", "-C", str(clone_dir), "remote"], ProcessAnswer(stdout="origin\ngitea\n")
    )
    git_fake.answer(
        ["git", "-C", str(clone_dir), "fetch", "--prune", "origin"],
        ProcessAnswer(returncode=128, stderr="fatal: could not read from remote repository\n"),
    )
    git_fake.answer(["git", "-C", str(clone_dir), "fetch", "--prune", "gitea"], ProcessAnswer())

    result = cli("repos", "sync", "--base-dir", str(repos_dir))

    assert result.exit_code == 1
    assert "origin" in result.output
    assert any(
        call.argv == ("git", "-C", str(clone_dir), "fetch", "--prune", "gitea")
        for call in git_fake.calls
    )
    assert not any("push" in call.argv for call in git_fake.calls)
