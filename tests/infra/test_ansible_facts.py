"""The Ansible tool environment comes from the `ansible-runner` on PATH (#4362), and its
`ansible-doc` lists the roles of the pinned collections (#6678)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.exceptions.infra import InfraReadError
from devops_cli.infra import ansible_facts
from devops_cli.infra.ansible_facts import AnsibleTool, ansible_tool
from tests.support.fakes.process import ProcessAnswer, ProcessFake


def _stand_in(folder: Path) -> Path:
    """An executable `ansible-runner` stand-in in `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    stand_in = folder / "ansible-runner"
    stand_in.write_text("#!/bin/sh\n", encoding="utf-8")
    stand_in.chmod(0o755)
    return stand_in


def test_the_tool_environment_is_the_folder_of_the_ansible_runner_on_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A link on PATH names the environment of the file that it points to, where the other
    Ansible commands are."""
    real = _stand_in(tmp_path / "venv" / "bin")
    on_path = tmp_path / "bin"
    on_path.mkdir()
    (on_path / "ansible-runner").symlink_to(real)
    monkeypatch.setenv("PATH", str(on_path))

    tool = ansible_tool()

    assert (tool.installed, tool.argv("ansible-config", "dump")) == (
        True,
        [str(real.parent.resolve() / "ansible-config"), "dump"],
    )


def test_no_ansible_runner_on_path_gives_no_tool_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no `ansible-runner` on PATH, no other folder gives the tool environment, and a dry run
    shows each command with no folder."""
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))

    tool = ansible_tool()

    assert (tool.installed, tool.argv("ansible-config", "dump")) == (
        False,
        ["ansible-config", "dump"],
    )


def test_a_role_listing_that_is_not_a_mapping_is_refused(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`ansible-doc -t role -l -j` prints a JSON list in place of the mapping of the roles."""
    tool = AnsibleTool(bin_dir=tmp_path / "bin")
    process_fake.answer([str(tmp_path / "bin" / "ansible-doc")], ProcessAnswer(stdout="[]\n"))

    with pytest.raises(InfraReadError) as raised:
        ansible_facts.read_collection_roles(tool, tmp_path, tmp_path / "collections")

    assert (
        raised.value.message
        == "ansible-doc -t role -l -j did not print the JSON that devops reads."
    )


def test_parse_list_hosts_keeps_play_order_and_deduplicates_across_plays() -> None:
    """`ansible-playbook --list-hosts` prints hosts in play order; parsing preserves order (#7366)."""
    stdout = """
playbook: ansible/playbooks/07_cluster_upgrade.yaml

  play #1 (k3s_server:k3s_agent): k3s_server:k3s_agent\tTAGS: [upgrade]
    pattern: ['k3s_server:k3s_agent']
    hosts (3):
      zeta.example.com
      alpha.example.com
      beta.example.com

  play #2 (k3s_agent:k3s_server): k3s_agent:k3s_server\tTAGS: []
    pattern: ['k3s_agent:k3s_server']
    hosts (2):
      alpha.example.com
      gamma.example.com
"""
    assert ansible_facts.parse_list_hosts(stdout) == (
        "zeta.example.com",
        "alpha.example.com",
        "beta.example.com",
        "gamma.example.com",
    )


def test_read_play_hosts_passes_sources_limit_tags_and_refuses_failure(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`read_play_hosts` passes the playbook, each inventory source, `--limit`, and `--tags` to
    `ansible-playbook --list-hosts`, and raises `InfraReadError` on nonzero exit (#7366)."""
    tool = AnsibleTool(bin_dir=tmp_path / "bin")
    process_fake.answer(
        [str(tmp_path / "bin" / "ansible-playbook")],
        ProcessAnswer(stdout="  play #1:\n    hosts (2):\n      zeta\n      alpha\n"),
    )

    order = ansible_facts.read_play_hosts(
        tool,
        tmp_path,
        "ansible/playbooks/07_cluster_upgrade.yaml",
        ("inv/hosts.yaml", "inv/extra.yaml"),
        pattern="k3s_server:k3s_agent",
        tags="upgrade",
    )
    assert order == ("zeta", "alpha")
    assert process_fake.calls[-1].argv == (
        str(tmp_path / "bin" / "ansible-playbook"),
        "ansible/playbooks/07_cluster_upgrade.yaml",
        "-i",
        "inv/hosts.yaml",
        "-i",
        "inv/extra.yaml",
        "--limit",
        "k3s_server:k3s_agent",
        "--tags",
        "upgrade",
        "--list-hosts",
    )

    process_fake.answer(
        [str(tmp_path / "bin" / "ansible-playbook")],
        ProcessAnswer(returncode=4, stderr="ERROR! Specified inventory leaves no hosts\n"),
    )
    with pytest.raises(InfraReadError, match="ansible-playbook --list-hosts"):
        ansible_facts.read_play_hosts(
            tool,
            tmp_path,
            "ansible/playbooks/07_cluster_upgrade.yaml",
            ("inv/hosts.yaml",),
        )


def test_install_requirements_merges_optional_env_keeping_target_collections_path(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Without `env`, `install_requirements` sets no `GIT_TERMINAL_PROMPT`; with it, it passes
    `GIT_TERMINAL_PROMPT=0` while preserving `ANSIBLE_COLLECTIONS_PATH` (#9619)."""
    tool = AnsibleTool(bin_dir=tmp_path / "bin")
    galaxy_bin = str(tmp_path / "bin" / "ansible-galaxy")
    req = tmp_path / "collections" / "requirements.yml"
    req.parent.mkdir()
    req.write_text("collections: []\n", encoding="utf-8")
    target = tmp_path / "installed"
    process_fake.answer([galaxy_bin], ProcessAnswer(returncode=0))

    ansible_facts.install_requirements(tool, tmp_path, target, requirements=req)
    ansible_facts.install_requirements(
        tool,
        tmp_path,
        target,
        requirements=req,
        env={"GIT_TERMINAL_PROMPT": "0", "ANSIBLE_COLLECTIONS_PATH": "/wrong"},
    )

    calls = [c for c in process_fake.calls if c.argv and c.argv[0] == galaxy_bin]
    assert len(calls) == 2
    assert calls[0].env is not None
    assert "GIT_TERMINAL_PROMPT" not in calls[0].env
    assert calls[1].env is not None
    assert calls[1].env["GIT_TERMINAL_PROMPT"] == "0"
    assert calls[1].env["ANSIBLE_COLLECTIONS_PATH"] == str(target)
