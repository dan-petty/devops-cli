"""What a check-mode run of a playbook shows on each host, and the id of a plan (#5124).

The job events are recorded runs of the pinned `ansible-runner` on the probe in
`tests/fixtures/infra/runner_events/probe/` (`tests/support/infra.py`): node-3 runs the k3s agent
role of dan-petty/homelab, node-1 a demo unit with a diff, a hidden diff, a `no_log` change, two
skips and a restart handler, node-2 a reboot, node-4 a task that fails, and node-5 the skips by a
`when` that names check mode.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devops_cli.infra.ad_hoc import read_job_events
from devops_cli.infra.ansible_facts import (
    REQUIREMENTS_FILE,
    AnsibleTool,
    parse_inventory,
)
from devops_cli.infra.plan import (
    host_pattern,
    host_plans,
    install_collections,
    nondisruptive_units,
    plan_id,
    plan_outcome,
    plan_tables,
    render_plan_footer,
)
from devops_cli.models.infra import (
    ChangedTask,
    FailedTask,
    HostPlan,
    InfraPlan,
    PlanContent,
    PlanStatus,
    PlanTask,
)
from tests.support.infra import recorded_events, recorded_read

_K3S_AGENT = "ansible/roles/k3s_agent/tasks/main.yaml"
_DEMO = "ansible/roles/demo/tasks/main.yaml"
_CHECK_WHEN = "ansible/playbooks/check_when.yaml"


def _hosts(
    run: str,
    project: Path,
    units: dict[str, frozenset[str]] | None = None,
    nodrain: dict[str, frozenset[str]] | None = None,
) -> dict[str, HostPlan]:
    plans = host_plans(recorded_events(run, project), project, units or {}, nodrain or {})
    return {plan.host: plan for plan in plans}


def test_the_k3s_agent_role_shows_a_hidden_diff_and_a_restart_of_its_unit(tmp_path: Path) -> None:
    """The two `no_log` reads of the join token change nothing: the stats count 2 changes."""
    assert _hosts("agent", tmp_path) == {
        "node-3.example.com": HostPlan(
            host="node-3.example.com",
            changed=(
                ChangedTask(
                    name="Deploy K3s agent configuration file",
                    path=f"{_K3S_AGENT}:18",
                    action="ansible.builtin.template",
                    diff_hidden=True,
                ),
                ChangedTask(
                    name="Ensure K3s-agent systemd service is started and enabled",
                    path=f"{_K3S_AGENT}:43",
                    action="ansible.builtin.systemd",
                ),
            ),
            disruptive=("service-restart:k3s-agent",),
        )
    }


def test_each_change_skip_and_handler_of_a_host_is_in_the_plan(tmp_path: Path) -> None:
    """A template with a diff, a copy with `diff: false`, a `no_log` copy that the stats count, a
    `command` that check mode skips, a `command` whose `when` is false, and the restart handler
    that the template notifies."""
    assert _hosts("site", tmp_path)["node-1.example.com"] == HostPlan(
        host="node-1.example.com",
        changed=(
            ChangedTask(
                name="Write the demo config", path=f"{_DEMO}:2", action="ansible.builtin.template"
            ),
            ChangedTask(
                name="Write the demo token with the diff hidden",
                path=f"{_DEMO}:9",
                action="ansible.builtin.copy",
                diff_hidden=True,
            ),
            ChangedTask(
                name="Write the demo secret with no log",
                path=f"{_DEMO}:16",
                action="ansible.builtin.copy",
                diff_hidden=True,
            ),
            ChangedTask(
                name="Restart the demo unit",
                path="ansible/roles/demo/handlers/main.yaml:2",
                action="ansible.builtin.systemd_service",
            ),
        ),
        disruptive=("service-restart:demo",),
        unchecked=(
            PlanTask(
                name="Load the demo module", path=f"{_DEMO}:23", action="ansible.builtin.command"
            ),
        ),
    )


def test_a_skip_by_a_when_that_names_check_mode_is_unchecked(tmp_path: Path) -> None:
    """A task and a loop item that check mode skips through a `when` that names
    `ansible_check_mode` are unchecked, because they need the change of an earlier task. A task
    whose first false `when` item does not name check mode is not unchecked (#5435)."""
    assert _hosts("check_when", tmp_path) == {
        "node-5.example.com": HostPlan(
            host="node-5.example.com",
            changed=(
                ChangedTask(
                    name="Add the demo source",
                    path=f"{_CHECK_WHEN}:11",
                    action="ansible.builtin.copy",
                ),
            ),
            unchecked=(
                PlanTask(
                    name="Install the demo package",
                    path=f"{_CHECK_WHEN}:18",
                    action="ansible.builtin.command",
                ),
                PlanTask(
                    name="Read the files of the demo package",
                    path=f"{_CHECK_WHEN}:23",
                    action="ansible.builtin.command",
                ),
            ),
        )
    }


def _skip(result: dict[str, Any]) -> dict[str, Any]:
    data = {
        "host": "node-1.example.com",
        "task": "Read the unit",
        "task_path": "/repo/site.yaml:9",
        "resolved_action": "ansible.builtin.command",
    }
    text = f"skipping: [node-1.example.com] => {json.dumps(result)}"
    return {"event": "runner_on_skipped", "counter": 1, "stdout": text, "event_data": data}


@pytest.mark.parametrize(
    ("result", "unchecked"),
    [
        pytest.param(
            {"results": [{"false_condition": "not ansible_check_mode"}]}, 1, id="loop-check-mode"
        ),
        pytest.param({"results": [{"false_condition": "unit_due"}]}, 0, id="loop-false-when"),
        pytest.param({"false_condition": "unit_due and ("}, 1, id="does-not-parse"),
        pytest.param({"false_condition": "my_ansible_check_mode"}, 0, id="longer-name"),
    ],
)
def test_the_false_when_of_a_skip_decides_whether_it_is_unchecked(
    tmp_path: Path, result: dict[str, Any], unchecked: int
) -> None:
    """A false `when` item that names `ansible_check_mode`, or that does not parse, makes the
    skip unchecked; another name, also a longer name that holds it, does not (#5435)."""
    (plan,) = host_plans([_skip(result)], tmp_path, {})

    assert len(plan.unchecked) == unchecked


def test_a_loop_item_that_check_mode_skips_is_unchecked(tmp_path: Path) -> None:
    """An item that a `when` with `ansible_check_mode` skips makes the loop unchecked; an item
    that is not a mapping does not (#5435)."""
    res = {"changed": False, "results": ["text", {"false_condition": "not ansible_check_mode"}]}

    (plan,) = host_plans([_event("ansible.builtin.command", res)], tmp_path, {})

    assert plan.unchecked == (
        PlanTask(name="Drain the node", path="/repo/site.yaml:5", action="ansible.builtin.command"),
    )


def test_a_meta_end_host_skip_by_a_false_when_is_checked(tmp_path: Path) -> None:
    """A meta: end_host task that a false when skipped is checked, not unchecked (#6334)."""
    event = {
        "event": "runner_on_skipped",
        "counter": 1,
        "stdout": (
            'skipping: [node1.example.com] => {"skip_reason": "end_host conditional evaluated to'
            ' False, continuing execution for node1.example.com"}'
        ),
        "event_data": {
            "host": "node1.example.com",
            "task": "Skip node that is NotReady or cordoned",
            "task_path": "/repo/site.yaml:12",
            "resolved_action": "ansible.builtin.meta",
        },
    }
    (plan,) = host_plans([event], tmp_path, {})
    assert plan.unchecked == ()


def test_a_conditional_result_false_skip_is_checked(tmp_path: Path) -> None:
    """A skip result with skip_reason 'Conditional result was False' is checked (#6334)."""
    event = {
        "event": "runner_on_skipped",
        "counter": 1,
        "stdout": (
            'skipping: [node1.example.com] => {"changed": false, "skip_reason": "Conditional'
            ' result was False", "skipped": true}'
        ),
        "event_data": {
            "host": "node1.example.com",
            "task": "Skip node that is NotReady or cordoned",
            "task_path": "/repo/site.yaml:12",
            "resolved_action": "ansible.builtin.meta",
        },
    }
    (plan,) = host_plans([event], tmp_path, {})
    assert plan.unchecked == ()


def test_a_skip_result_in_color_stays_unchecked(tmp_path: Path) -> None:
    """In a color terminal the callback puts color codes around the text of each skip, so the
    result after `=> ` does not read as JSON, and a skip by a false `when` is unchecked: the safe
    side. The run turns the color off (#5352), so a plan does not read such a skip."""
    remove_unit = PlanTask(
        name="Remove the old demo unit", path=f"{_DEMO}:27", action="ansible.builtin.command"
    )
    install_agent = PlanTask(
        name="Download and execute K3s agent installation script",
        path=f"{_K3S_AGENT}:31",
        action="ansible.builtin.shell",
    )
    added = {"node-1.example.com": (remove_unit,), "node-3.example.com": (install_agent,)}
    plain = _hosts("site", tmp_path)

    assert _hosts("site_color", tmp_path) == {
        host: plan.model_copy(update={"unchecked": plan.unchecked + added.get(host, ())})
        for host, plan in plain.items()
    }


def test_a_reboot_task_is_disruptive(tmp_path: Path) -> None:
    assert _hosts("site", tmp_path)["node-2.example.com"] == HostPlan(
        host="node-2.example.com",
        changed=(
            ChangedTask(
                name="Reboot the host",
                path="ansible/playbooks/site.yaml:22",
                action="ansible.builtin.reboot",
            ),
        ),
        disruptive=("reboot",),
    )


def test_a_failed_task_marks_the_plan_failed(tmp_path: Path) -> None:
    hosts = _hosts("site", tmp_path)

    assert hosts["node-4.example.com"].failed == (
        FailedTask(
            name="Read the cluster state",
            path="ansible/playbooks/site.yaml:35",
            action="ansible.builtin.command",
            reason="The command exited with a non-zero return code.",
        ),
    )
    assert plan_outcome(tuple(hosts.values()), "failed", 2, "") == (PlanStatus.FAILED, None)


@pytest.mark.parametrize(
    ("status", "returncode", "detail", "outcome"),
    [
        pytest.param("successful", 0, "", (PlanStatus.OK, None), id="successful"),
        pytest.param(
            "timeout",
            254,
            "",
            (PlanStatus.FAILED, "The check-mode run passed its time limit and stopped."),
            id="timeout",
        ),
        pytest.param(
            "failed",
            1,
            "ERROR! the playbook: site.yaml could not be found",
            (PlanStatus.FAILED, "ERROR! the playbook: site.yaml could not be found"),
            id="no-host-event",
        ),
    ],
)
def test_a_run_that_does_not_end_successful_is_a_failed_plan(
    status: str, returncode: int, detail: str, outcome: tuple[PlanStatus, str | None]
) -> None:
    assert plan_outcome((), status, returncode, detail) == outcome


def test_a_unit_that_the_host_lists_as_nondisruptive_is_not_disruptive(tmp_path: Path) -> None:
    listing = recorded_read("inventory", tmp_path)
    listing["_meta"]["hostvars"]["node-1.example.com"]["devops_infra_nondisruptive_units"] = [
        "demo"
    ]
    units = nondisruptive_units(parse_inventory(listing))

    node = _hosts("site", tmp_path, units)["node-1.example.com"]

    assert units == {"node-1.example.com": frozenset({"demo"})}
    assert (len(node.changed), node.disruptive) == (4, ())


def test_a_templated_list_of_nondisruptive_units_is_not_read(tmp_path: Path) -> None:
    """Only Ansible renders a template, so every restart stays disruptive."""
    listing = recorded_read("inventory", tmp_path)
    listing["_meta"]["hostvars"]["node-1.example.com"]["devops_infra_nondisruptive_units"] = (
        "{{ units }}"
    )

    assert nondisruptive_units(parse_inventory(listing)) == {}


def test_a_unit_that_the_host_lists_for_a_nodrain_restart_gets_the_nodrain_class(
    tmp_path: Path,
) -> None:
    """A restart of a unit of `devops_infra_restart_nodrain_units` needs a cordon and no drain, so
    the plan gives it its own class (#6338)."""
    from devops_cli.infra.plan import nodrain_units

    listing = recorded_read("inventory", tmp_path)
    listing["_meta"]["hostvars"]["node-3.example.com"]["devops_infra_restart_nodrain_units"] = [
        "k3s-agent"
    ]
    nodrain = nodrain_units(parse_inventory(listing))

    node = _hosts("agent", tmp_path, nodrain=nodrain)["node-3.example.com"]

    assert nodrain == {"node-3.example.com": frozenset({"k3s-agent"})}
    assert (len(node.changed), node.disruptive) == (
        2,
        ("service-restart-nodrain:k3s-agent",),
    )


def test_a_templated_nodrain_list_lists_no_unit(tmp_path: Path) -> None:
    """Only Ansible renders a template, so a templated no-drain list lists no unit and every
    restart stays disruptive."""
    from devops_cli.infra.plan import nodrain_units

    listing = recorded_read("inventory", tmp_path)
    listing["_meta"]["hostvars"]["node-3.example.com"]["devops_infra_restart_nodrain_units"] = (
        "{{ units }}"
    )

    assert nodrain_units(parse_inventory(listing)) == {}
    assert _hosts("agent", tmp_path)["node-3.example.com"].disruptive == (
        "service-restart:k3s-agent",
    )


@pytest.mark.parametrize(
    ("disruptive", "skips"),
    [
        pytest.param((), False, id="no-class"),
        pytest.param(("service-restart-nodrain:k3s",), True, id="one-nodrain"),
        pytest.param(
            ("service-restart-nodrain:k3s", "service-restart-nodrain:k3s-agent"),
            True,
            id="two-nodrain",
        ),
        pytest.param(("service-restart:k3s",), False, id="drain"),
        pytest.param(("service-restart-nodrain:k3s", "reboot"), False, id="nodrain-and-reboot"),
    ],
)
def test_a_host_skips_the_drain_only_when_each_of_its_classes_is_a_nodrain_restart(
    disruptive: tuple[str, ...], skips: bool
) -> None:
    from devops_cli.infra.plan import skips_drain

    assert skips_drain(disruptive) is skips


def _event(action: str, res: dict[str, Any]) -> dict[str, Any]:
    data = {
        "host": "node-1.example.com",
        "task": "Drain the node",
        "task_path": "/repo/site.yaml:5",
        "resolved_action": action,
        "res": res,
    }
    return {"event": "runner_on_ok", "counter": 1, "event_data": data}


@pytest.mark.parametrize(
    ("action", "res", "disruptive"),
    [
        pytest.param(
            "kubernetes.core.k8s_drain",
            {"changed": True, "invocation": {"module_args": {"state": "drain"}}},
            ("drain",),
            id="drain",
        ),
        pytest.param(
            "kubernetes.core.k8s_drain",
            {"changed": True, "invocation": {"module_args": {"state": "cordon"}}},
            (),
            id="cordon",
        ),
        pytest.param(
            "ansible.builtin.service",
            {
                "changed": True,
                "name": "chrony",
                "invocation": {"module_args": {"state": "stopped"}},
            },
            ("service-restart:chrony",),
            id="stop",
        ),
        pytest.param(
            "ansible.builtin.systemd_service",
            {
                "changed": True,
                "name": "chrony",
                "invocation": {"module_args": {"state": "started"}},
            },
            (),
            id="start",
        ),
        pytest.param(
            "ansible.builtin.systemd",
            {"changed": True, "name": "chrony", "state": "started"},
            ("service-restart:chrony",),
            id="no-arguments-safe-side",
        ),
        pytest.param(
            "ansible.builtin.systemd",
            {
                "changed": False,
                "name": "chrony",
                "invocation": {"module_args": {"state": "restarted"}},
            },
            (),
            id="unchanged",
        ),
    ],
)
def test_the_disruptive_class_comes_from_the_action_and_its_arguments(
    action: str, res: dict[str, Any], disruptive: tuple[str, ...]
) -> None:
    [plan] = host_plans([_event(action, res)], Path("/repo"), {})

    assert plan.disruptive == disruptive


@pytest.mark.parametrize(
    ("limit", "offline", "pattern"),
    [
        pytest.param(None, "offline", "all:!offline", id="all-hosts"),
        pytest.param(
            "node-5.example.com", "offline", "node-5.example.com:!offline", id="offline-host"
        ),
        pytest.param("a,b", "offline", "a,b,!offline", id="comma-limit"),
        pytest.param("k3s_agent", None, "k3s_agent", id="no-offline-group"),
        pytest.param("gpu_nodes", "offline", "gpu_nodes:!offline", id="single-group"),
    ],
)
def test_a_host_in_the_offline_group_is_never_in_the_limit(
    limit: str | None, offline: str | None, pattern: str
) -> None:
    assert host_pattern(limit, offline) == pattern


def _content(tmp_path: Path, **changes: Any) -> PlanContent:
    hosts = tuple(_hosts("agent", tmp_path).values())
    fields: dict[str, Any] = {
        "repo": "example-org/infra",
        "ref": "origin/main",
        "commit": "a" * 40,
        "playbook": "ansible/playbooks/site.yaml",
        "limit": "node-3.example.com",
        "host_pattern": "node-3.example.com:!offline",
        "tags": None,
        "inventory_hash": "b" * 64,
        "status": PlanStatus.OK,
        "hosts": hosts,
    }
    return PlanContent(**(fields | changes))


def test_the_same_events_give_the_same_plan_id(tmp_path: Path) -> None:
    first, second = _content(tmp_path / "one"), _content(tmp_path / "two")

    assert plan_id(first) == plan_id(second)
    assert len(plan_id(first)) == 64


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"commit": "c" * 40}, id="commit"),
        pytest.param(
            {"limit": "node-4.example.com", "host_pattern": "node-4.example.com:!offline"},
            id="limit",
        ),
    ],
)
def test_another_commit_or_limit_gives_another_plan_id(
    tmp_path: Path, changes: dict[str, Any]
) -> None:
    assert plan_id(_content(tmp_path, **changes)) != plan_id(_content(tmp_path))


def test_the_events_read_in_counter_order_without_a_partial_file(tmp_path: Path) -> None:
    """ansible-runner renames each event file into place; a stopped run can leave the callback's
    `<uuid>-partial.json`."""
    events = recorded_events("agent", tmp_path)
    for event in reversed(events):
        name = f"{event['counter']}-{event['uuid']}.json"
        (tmp_path / name).write_text(json.dumps(event), encoding="utf-8")
    (tmp_path / f"{events[0]['uuid']}-partial.json").write_text("{}", encoding="utf-8")

    assert read_job_events(tmp_path) == events


def test_install_collections_uses_requirements_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project with only `collections/requirements.yaml` installs from that file."""
    colls = tmp_path / "collections"
    colls.mkdir()
    yaml_file = colls / "requirements.yaml"
    yaml_file.write_text("collections:\n  - name: example.infra\n", encoding="utf-8")

    tool = AnsibleTool(bin_dir=tmp_path / "bin")
    installed: list[Path] = []

    def fake_install(
        tool: AnsibleTool,
        project: Path,
        target: Path,
        requirements: Path | None = None,
        *,
        env: dict[str, str] | None = None,
    ) -> None:
        installed.append(requirements if requirements is not None else project / REQUIREMENTS_FILE)

    monkeypatch.setattr("devops_cli.infra.plan.install_requirements", fake_install)
    target = install_collections(tool, tmp_path)

    assert target is not None
    assert installed == [yaml_file]


def test_install_collections_disables_git_prompt_and_explains_git_failures_and_timeouts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: Any
) -> None:
    """`install_collections` passes `GIT_TERMINAL_PROMPT=0`, explains ADR 0061 + supported
    sources on Git failures/timeouts, keeps generic errors for Galaxy failures/timeouts, and
    keeps public Git installs working (#9619)."""
    import subprocess

    from devops_cli.exceptions.infra import InfraReadError
    from tests.support.fakes.process import ProcessAnswer

    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path / "data"))
    tool = AnsibleTool(bin_dir=tmp_path / "bin")
    galaxy_bin = str(tmp_path / "bin" / "ansible-galaxy")

    # 1. Successful public type: git requirement -> passes GIT_TERMINAL_PROMPT=0 and returns folder.
    proj_pub = tmp_path / "pub"
    (proj_pub / "collections").mkdir(parents=True)
    (proj_pub / "collections" / "requirements.yml").write_text(
        "collections:\n  - name: community.public\n    type: git\n    source: https://example.com/pub.git\n",
        encoding="utf-8",
    )
    process_fake.answer([galaxy_bin], ProcessAnswer(returncode=0))
    folder = install_collections(tool, proj_pub)
    assert folder is not None
    galaxy_calls = [c for c in process_fake.calls if c.argv and c.argv[0] == galaxy_bin]
    assert len(galaxy_calls) == 1
    assert galaxy_calls[0].env is not None
    assert galaxy_calls[0].env.get("GIT_TERMINAL_PROMPT") == "0"

    # 2. Failed private type: git requirement -> names collection, ADR 0061, 5 sources, exit code, detail.
    proj_priv = tmp_path / "priv"
    (proj_priv / "collections").mkdir(parents=True)
    (proj_priv / "collections" / "requirements.yml").write_text(
        "collections:\n  - name: community.private\n    type: git\n    source: https://example.com/priv.git\n",
        encoding="utf-8",
    )
    process_fake.answer(
        [galaxy_bin],
        ProcessAnswer(
            returncode=1, stderr="fatal: could not read Username for 'https://example.com'\n"
        ),
    )
    with pytest.raises(InfraReadError) as git_fail:
        install_collections(tool, proj_priv)
    msg = git_fail.value.message
    for expected in (
        "community.private",
        "ADR 0061",
        "type: galaxy",
        "type: file",
        "type: dir",
        "type: subdirs",
        "type: url",
        "exit code 1",
        "fatal: could not read Username",
    ):
        assert expected in msg

    # 3 & 4. Timed-out type: git and type: galaxy requirements.
    def _timeout(*args: Any, **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired(cmd="ansible-galaxy", timeout=600)

    proj_gal = tmp_path / "gal"
    (proj_gal / "collections").mkdir(parents=True)
    (proj_gal / "collections" / "requirements.yml").write_text(
        "collections:\n  - name: community.general\n    type: galaxy\n",
        encoding="utf-8",
    )
    with monkeypatch.context() as mp:
        mp.setattr("devops_cli.infra.plan.install_requirements", _timeout)
        with pytest.raises(InfraReadError) as git_to:
            install_collections(tool, proj_priv)
        for expected in (
            "community.private",
            "ADR 0061",
            "type: galaxy",
            "type: file",
            "type: dir",
            "type: subdirs",
            "type: url",
            "600",
        ):
            assert expected in git_to.value.message

        with pytest.raises(InfraReadError) as gal_to:
            install_collections(tool, proj_gal)
        assert "600" in gal_to.value.message
        assert "ADR 0061" not in gal_to.value.message

    # 5. Failed type: galaxy requirement -> generic error with exit code 1 and no ADR 0061.
    process_fake.answer(
        [galaxy_bin],
        ProcessAnswer(returncode=1, stderr="ERROR! Unable to reach Galaxy\n"),
    )
    with pytest.raises(InfraReadError) as gal_fail:
        install_collections(tool, proj_gal)
    assert "ansible-galaxy collection install stopped with exit code 1" in gal_fail.value.message
    assert "ADR 0061" not in gal_fail.value.message


def test_host_plans_keeps_play_order_while_report_tables_sort_and_footer_states_apply_order(
    tmp_path: Path,
) -> None:
    """`host_plans` keeps `host_order` (`zeta` before `alpha`), `plan_tables` sorts rows by host
    name (`alpha` before `zeta`), and `render_plan_footer` states the disruptive apply order
    (`zeta` before `alpha`) before `Plan <id>` (#7366)."""
    events = [
        {
            "event": "runner_on_ok",
            "event_data": {
                "host": "alpha",
                "task": "Reboot alpha",
                "task_action": "ansible.builtin.reboot",
                "task_path": f"{tmp_path}/site.yaml:4",
                "res": {"changed": True},
            },
        },
        {
            "event": "runner_on_ok",
            "event_data": {
                "host": "zeta",
                "task": "Reboot zeta",
                "task_action": "ansible.builtin.reboot",
                "task_path": f"{tmp_path}/site.yaml:4",
                "res": {"changed": True},
            },
        },
    ]
    hosts = host_plans(events, tmp_path, {}, host_order=("zeta", "alpha"))
    assert [host.host for host in hosts] == ["zeta", "alpha"]

    plan = InfraPlan(
        **_content(tmp_path, hosts=hosts).model_dump(),
        id="c" * 64,
        created="2026-11-28T00:00:00Z",
        runner_ident="ident-1",
        folder=str(tmp_path / "plans" / ("c" * 64)),
    )
    _, host_cells, _, task_cells = plan_tables(plan)
    footer = render_plan_footer(plan)

    assert [row[0] for row in host_cells] == ["alpha", "zeta"]
    assert [row[0] for row in task_cells] == ["alpha", "zeta"]
    apply_line = next(line for line in footer if "zeta" in line and "alpha" in line)
    assert apply_line.index("zeta") < apply_line.index("alpha")
    assert footer[-1].startswith("Plan ")
