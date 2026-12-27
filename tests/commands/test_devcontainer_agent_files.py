"""The files that `devops devcontainer post-start` and `init --agent-files` give the coding agents."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import CONST_WORKSPACE_SKILLS
from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.paths import REPO_ROOT

# The files that agents read in the root of a folder, and the folder of the skills.
_AGENT_PATHS = (".agents", ".claude", ".mcp.json", ".vscode", "kilo.jsonc")
_CLIENT_FILES = (".claude/settings.json", ".mcp.json")
_STARTS_A_PROGRAM = (".pre-commit-config.yaml", "pyproject.toml")


@pytest.fixture(autouse=True)
def container_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path]
) -> None:
    """A start of a container with its own home folder, no minikube and no Kubernetes context."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEVOPS_MINIKUBE_AUTOSTART", "false")
    config(k8s={"context": ""})


@pytest.fixture
def workspace(tmp_path: Path, git_fake: GitFake) -> Path:
    """A folder with `repos/` and no `pyproject.toml`. The folder of each clone names its origin."""
    git_fake.answer(["git", "config", "--global"], ProcessAnswer())
    git_fake.answer(["git", "remote", "get-url", "origin"], _origin_by_folder)
    folder = tmp_path / "dev"
    (folder / "repos").mkdir(parents=True)
    return folder


def _origin_by_folder(call: ProcessCall) -> ProcessAnswer:
    clone = Path(str(call.cwd))
    return ProcessAnswer(stdout=f"git@github.com:{clone.parent.name}/{clone.name}.git\n")


def _clone_with_skills(workspace: Path, name: str) -> Path:
    """A clone at `repos/<name>` that holds each skill of devops-cli, `new-scaffold` too."""
    clone = workspace / "repos" / name
    (clone / ".git").mkdir(parents=True)
    for skill in (*CONST_WORKSPACE_SKILLS, "new-scaffold"):
        folder = clone / ".claude" / "skills" / skill
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"# {skill} of {name}\n", encoding="utf-8")
    return clone


def _content(folder: Path) -> dict[str, tuple[str, int]]:
    """The text and the time of the last change of each agent file and skill in `folder`."""
    return {
        str(path.relative_to(folder)): (
            path.read_text(encoding="utf-8"),
            path.lstat().st_mtime_ns,
        )
        for name in _AGENT_PATHS
        for path in [folder / name, *(folder / name).rglob("*", recurse_symlinks=True)]
        if path.is_file()
    }


def test_post_start_gives_a_repos_workspace_its_claude_files_one_time(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """The first start writes the settings and the MCP file, and a second start changes no file."""
    first = cli("devcontainer", "post-start", "--workspace", str(workspace))
    written = _content(workspace)
    second = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (first.exit_code, second.exit_code) == (0, 0)
    assert sorted(written) == sorted(_CLIENT_FILES)
    assert _content(workspace) == written


def test_the_server_of_a_repos_workspace_starts_the_devops_on_path(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """The workspace has no Python project, so its server cannot start with `uv run`. The command
    has no path, because a path of one host is wrong on each other host."""
    cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert json.loads((workspace / ".mcp.json").read_text(encoding="utf-8")) == {
        "mcpServers": {
            "devops-cli": {
                "command": "devops",
                "args": ["mcp", "serve", "--transport", "stdio"],
            }
        }
    }


def test_post_start_keeps_the_files_that_a_workspace_has(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """A person can change each file, so a start leaves it as it is."""
    _clone_with_skills(workspace, "dan-petty/devops-cli")
    own_skill = workspace / ".claude" / "skills" / "ask-jev" / "SKILL.md"
    own_skill.parent.mkdir(parents=True)
    own_skill.write_text("# mine\n", encoding="utf-8")
    for name in _CLIENT_FILES:
        (workspace / name).write_text("{}\n", encoding="utf-8")

    cli("devcontainer", "post-start", "--workspace", str(workspace))

    kept = {name: text for name, (text, _) in _content(workspace).items()}
    assert {name: kept[name] for name in _CLIENT_FILES} == dict.fromkeys(_CLIENT_FILES, "{}\n")
    assert kept[".claude/skills/ask-jev/SKILL.md"] == "# mine\n"


def test_post_start_links_the_skills_for_more_than_one_repository(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """Each skill of the table resolves to its text in the clone, also when the workspace moves.
    `new-scaffold` writes only files of devops-cli, so it gets no link."""
    _clone_with_skills(workspace, "dan-petty/devops-cli")

    cli("devcontainer", "post-start", "--workspace", str(workspace))
    moved = workspace.rename(workspace.with_name("moved"))

    skills = moved / ".claude" / "skills"
    assert {link.name: (link / "SKILL.md").read_text("utf-8") for link in skills.iterdir()} == {
        name: f"# {name} of dan-petty/devops-cli\n" for name in CONST_WORKSPACE_SKILLS
    }


def test_post_start_repairs_a_skill_link_whose_clone_moved(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """A link to the old folder of the clone resolves to nothing, so the start replaces it."""
    _clone_with_skills(workspace, "dan-petty/devops-cli")
    link = workspace / ".claude" / "skills" / "ask-jev"
    link.parent.mkdir(parents=True)
    link.symlink_to("../../repos/devops-cli/.claude/skills/ask-jev")

    cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (link / "SKILL.md").read_text("utf-8") == "# ask-jev of dan-petty/devops-cli\n"


def test_a_python_project_that_holds_clones_gets_the_skill_links_also(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """The links depend on the clones only, so a `pyproject.toml` in the folder changes nothing.
    The start repairs a broken link, makes a missing one, and keeps a skill of the folder and a
    link that resolves. The MCP server is that of a project."""
    (workspace / "pyproject.toml").write_text('[project]\nname = "dev"\n', encoding="utf-8")
    _clone_with_skills(workspace, "dan-petty/devops-cli")
    broken, own, elsewhere, *missing = CONST_WORKSPACE_SKILLS
    skills = workspace / ".claude" / "skills"
    (skills / own).mkdir(parents=True)
    (skills / own / "SKILL.md").write_text("# mine\n", encoding="utf-8")
    (skills / broken).symlink_to(f"../../repos/devops-cli/.claude/skills/{broken}")
    (skills / elsewhere).symlink_to(own)

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert result.exit_code == 0, result.output
    assert {link.name: (link / "SKILL.md").read_text("utf-8") for link in skills.iterdir()} == {
        own: "# mine\n",
        elsewhere: "# mine\n",
        **{name: f"# {name} of dan-petty/devops-cli\n" for name in (broken, *missing)},
    }
    server = json.loads((workspace / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert [entry["command"] for entry in server.values()] == ["uv"]


def test_a_clone_of_another_owner_gives_no_skill(cli: Callable[..., Any], workspace: Path) -> None:
    """An agent follows the text of a skill, so a foreign clone with the name gives none."""
    _clone_with_skills(workspace, "someone/devops-cli")

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (result.exit_code, (workspace / ".claude" / "skills").exists()) == (0, False)


def test_a_fork_in_the_own_organisation_gives_the_skills(
    cli: Callable[..., Any], workspace: Path, config: Callable[..., Path]
) -> None:
    """A person who works on a fork has the skills in the clone of that fork."""
    config(github={"default_org": "my-org"})
    _clone_with_skills(workspace, "my-org/devops-cli")

    cli("devcontainer", "post-start", "--workspace", str(workspace))

    links = (workspace / ".claude" / "skills").iterdir()
    assert sorted(link.name for link in links) == sorted(CONST_WORKSPACE_SKILLS)


def test_a_folder_that_is_no_project_and_holds_no_clones_gets_no_agent_file(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """Without `pyproject.toml` and `repos/` nothing says that agents work in the folder."""
    (workspace / "repos").rmdir()

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (result.exit_code, _content(workspace)) == (0, {})


def test_init_agent_files_keeps_the_manifest(cli: Callable[..., Any], workspace: Path) -> None:
    """The option adds the agent files to a folder that has a manifest, which `init` refuses."""
    manifest = workspace / ".devcontainer" / "devcontainer.json"
    manifest.parent.mkdir()
    manifest.write_text('{"name": "mine"}\n', encoding="utf-8")

    first = cli("devcontainer", "init", str(workspace), "--agent-files")
    second = cli("devcontainer", "init", str(workspace), "--agent-files")

    assert (first.exit_code, second.exit_code) == (0, 0)
    assert manifest.read_text(encoding="utf-8") == '{"name": "mine"}\n'
    assert sorted(_content(workspace)) == sorted(_CLIENT_FILES)
    assert "exists already" in second.output


def test_init_agent_files_gives_a_project_the_files_of_each_client(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """A project gets the same files as from `init`, and no manifest."""
    project = tmp_path / "demo"
    project.mkdir()
    (project / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")

    result = cli("devcontainer", "init", str(project), "--agent-files")

    assert (result.exit_code, (project / ".devcontainer").exists()) == (0, False)
    assert sorted(_content(project)) == [
        ".agents/hooks.json",
        ".claude/settings.json",
        ".mcp.json",
        ".vscode/mcp.json",
        "kilo.jsonc",
    ]


def test_init_agent_files_writes_nothing_in_a_dry_run(
    cli: Callable[..., Any], workspace: Path
) -> None:
    """A dry run names the folder and leaves it as it is."""
    result = cli("devcontainer", "init", str(workspace), "--agent-files", "--dry-run")

    assert (result.exit_code, _content(workspace)) == (0, {})
    assert "Would write the missing agent files" in result.output


@pytest.mark.live("git")
@pytest.mark.parametrize("holds_clones", [False, True])
def test_a_start_of_a_clone_at_another_path_changes_no_tracked_file(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, holds_clones: bool
) -> None:
    """A start in a clone of this repository leaves `git status` empty, and the Antigravity file
    names the folder of that clone (#11370). The clone holds the tracked files that agents read, and
    no file that makes the start run uv or pre-commit. It can hold clones under `repos/` itself."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    clone = tmp_path / "elsewhere" / "devops-cli"
    tracked = _git(REPO_ROOT, "ls-files", "--", ".agents", ".claude", ".vscode", ".github/*.md")
    roots = _git(REPO_ROOT, "ls-files", "--", ":(glob)*")
    for name in (*tracked.splitlines(), *roots.splitlines()):
        source = REPO_ROOT / name
        if name in _STARTS_A_PROGRAM or not (source.is_file() or source.is_symlink()):
            continue
        (clone / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, clone / name, follow_symlinks=False)
    _git(clone, "init", "--quiet")
    _commit_all(clone, "--force")
    if holds_clones:
        _real_clone_with_skills(clone)

    result = cli("devcontainer", "post-start", "--workspace", str(clone))

    antigravity = json.loads((clone / ".agents" / "mcp_config.json").read_text(encoding="utf-8"))
    assert (result.exit_code, _git(clone, "status", "--short")) == (0, "")
    assert antigravity["mcpServers"]["devops-cli"]["cwd"] == str(clone)


@pytest.mark.live("git")
@pytest.mark.parametrize("folder", [".", "tools/dev"], ids=["root", "subfolder"])
@pytest.mark.parametrize("ignored", [True, False])
def test_the_antigravity_copy_of_a_project_is_no_new_file_in_git(
    cli: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    folder: str,
    ignored: bool,
) -> None:
    """The copy holds paths of one machine, and each project now has the folder `.agents/`. So a
    start writes the copy only where git ignores it. It keeps a copy that is there up to date."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    checkout = tmp_path / "product"
    workspace = checkout / folder
    workspace.mkdir(parents=True)
    (workspace / "pyproject.toml").write_text("[tool.ruff]\n", encoding="utf-8")
    (checkout / ".gitignore").write_text("mcp_config.json\n" if ignored else "", encoding="utf-8")
    _git(checkout, "init", "--quiet")
    cli("devcontainer", "init", str(workspace), "--agent-files")
    _commit_all(checkout)
    copy = workspace / ".agents" / "mcp_config.json"

    cli("devcontainer", "post-start", "--workspace", str(workspace))
    after = (_git(checkout, "status", "--short"), copy.exists())
    copy.write_text("{}\n", encoding="utf-8")
    cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert after == ("", ignored)
    assert "mcpServers" in json.loads(copy.read_text(encoding="utf-8"))


@pytest.mark.live("git")
@pytest.mark.parametrize("folder", [".", "tools/dev"], ids=["root", "subfolder"])
@pytest.mark.parametrize("project", [True, False])
def test_a_git_checkout_that_holds_clones_gets_no_link(
    cli: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    folder: str,
    project: bool,
) -> None:
    """Git does not track the clones under `repos/`. A link to one would show as a new file in
    `git status`, and be broken in each other checkout after a commit."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    checkout = tmp_path / "product"
    workspace = checkout / folder
    (workspace / "repos").mkdir(parents=True)
    (checkout / ".gitignore").write_text("repos/\n", encoding="utf-8")
    if project:
        (workspace / "pyproject.toml").write_text("[tool.ruff]\n", encoding="utf-8")
    _git(checkout, "init", "--quiet")
    cli("devcontainer", "init", str(workspace), "--agent-files")
    _commit_all(checkout)
    _real_clone_with_skills(workspace)

    result = cli("devcontainer", "post-start", "--workspace", str(workspace))

    assert (result.exit_code, _git(checkout, "status", "--short")) == (0, "")


def _real_clone_with_skills(workspace: Path) -> None:
    clone = _clone_with_skills(workspace, "dan-petty/devops-cli")
    _git(clone, "init", "--quiet")
    _git(clone, "remote", "add", "origin", "git@github.com:dan-petty/devops-cli.git")


def _commit_all(folder: Path, *options: str) -> None:
    _git(folder, "add", "--all", *options)
    _git(folder, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "start")


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=folder, check=True, capture_output=True, text=True
    ).stdout
