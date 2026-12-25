"""`devops infra apply`: the apply of a saved plan, one disruptive node at a time (#5125).

Each test plans first with `devops infra plan`, so the apply reads a real plan record. The repo is
the homelab-shaped fixture at the head of its default branch. `ansible-runner` writes the recorded
events of the run `site` of the hosts of each limit (`answer_runs`), and a fake `kubectl` answers
from a set of nodes (`FakeCluster`). Both write each step in one list. The `clock` fixture makes
each wait return at once.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import httpx2
import pytest
from syrupy.assertion import SnapshotAssertion

from devops_cli.infra.nodes import kubectl_argv
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.infra import (
    COLOR_TERM,
    KUBE_CONTEXT,
    ORIGIN_COMMIT,
    SSH_KEY_NAME,
    FakeCluster,
    FakeCNPGCluster,
    FakeNode,
    answer_default_branch,
    answer_keyscan,
    answer_runs,
    git_command,
    in_export,
    is_check_run,
    limit_hosts,
    recorded_read,
    selector_pod,
    site_events,
    terminal_events,
)

REPO = "example-org/infra"
PLAYBOOK = "ansible/playbooks/03_k3s.yaml"
NODE_1 = "node-1.example.com"
NODE_2 = "node-2.example.com"
NODE_3 = "node-3.example.com"
NODE_4 = "node-4.example.com"
_PR_COMMIT = "0123456789abcdef0123456789abcdef01234567"
_GVISOR_LABEL = "node-restriction.kubernetes.io/gvisor"
_LEFT_OUT = (
    "The health gate left out the critical alert NodeNotReady: its node node-5 is out of service"
)


class Lab:
    """The repo, its entry, the runs and the cluster of one test."""

    def __init__(
        self,
        cli: Callable[..., Any],
        process_fake: ProcessFake,
        write_entry: Callable[[str], Path],
        cluster: FakeCluster,
        steps: list[str],
        bin_dir: Path,
    ) -> None:
        self.cli = cli
        self.process_fake = process_fake
        self.write_entry = write_entry
        self.cluster = cluster
        self.steps = steps
        self.bin_dir = bin_dir

    def plan(
        self, limit: str, *extra: str, env: Mapping[str, str | None] | None = None
    ) -> dict[str, Any]:
        """Plan the playbook on `limit` at the level full, and give the plan record. `env` changes
        the environment of the person, such as the terminal."""
        self.write_entry("full")
        result = self.cli(
            "infra", "plan", REPO, PLAYBOOK, "--limit", limit, *extra, "-f", "json", env=env
        )
        assert result.exit_code == 0, result.output
        self.steps.clear()
        return dict(json.loads(result.output))

    def apply(
        self,
        plan: dict[str, Any],
        *extra: str,
        level: str = "full",
        env: Mapping[str, str | None] | None = None,
    ) -> Any:
        self.write_entry(level)
        limit = ("--limit", plan["limit"]) if plan["limit"] else ()
        argv = ("infra", "apply", REPO, PLAYBOOK, "--plan", plan["id"], *limit, *extra)
        return self.cli(*argv, "--auto-approve", env=env)

    def apply_json(
        self,
        plan: dict[str, Any],
        *extra: str,
        level: str = "full",
        env: Mapping[str, str | None] | None = None,
    ) -> Any:
        return self.apply(plan, *extra, "-f", "json", level=level, env=env)

    def runs(self, events: Callable[[ProcessCall, Path], list[dict[str, Any]]]) -> None:
        """Answer the next runs with `events`."""
        answer_runs(self.process_fake, self.bin_dir, events=events, steps=self.steps)


@pytest.fixture
def lab(
    cli: Callable[..., Any],
    infra_repo: Path,
    ansible_installed: Path,
    ssh_key_dir: Path,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    clock: ClockFake,
) -> Lab:
    """The repo at the head of origin/main with its inventory, the key of `devops ssh`, nodes
    node-1 to node-4 in the kube context, and a way to write the entry at an agent access
    level."""
    answer_default_branch(process_fake, infra_repo)
    raw_inventory = recorded_read("inventory", infra_repo)
    listing = json.dumps(raw_inventory)
    process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(listing, infra_repo)
    )
    default_hosts = sorted(raw_inventory["_meta"]["hostvars"])
    process_fake.answer(
        [str(ansible_installed / "ansible-playbook")],
        ProcessAnswer(
            stdout=f"  play #1:\n    hosts ({len(default_hosts)}):\n"
            + "".join(f"      {host}\n" for host in default_hosts)
        ),
    )
    process_fake.answer([str(ansible_installed / "ansible-galaxy")], ProcessAnswer())
    answer_keyscan(process_fake)
    process_fake.answer(
        [str(ansible_installed / "ansible-config")],
        in_export(json.dumps(recorded_read("config", infra_repo)), infra_repo),
    )
    steps: list[str] = []
    cluster = FakeCluster.of(*(FakeNode(f"node-{n}") for n in range(1, 5)))
    cluster.steps = steps
    cluster.install(process_fake)
    answer_runs(process_fake, ansible_installed, steps=steps)

    def entry(level: str) -> Path:
        fields = {
            "repo": REPO,
            "path": str(infra_repo),
            "kube_context": KUBE_CONTEXT,
            "agent_access": level,
        }
        return config(infra={"repos": [fields]}, ssh={"key_dir": str(ssh_key_dir)})

    entry("full")
    return Lab(cli, process_fake, entry, cluster, steps, ansible_installed)


def _hosts(result: Any) -> dict[str, dict[str, Any]]:
    report = json.loads(result.output)
    return {host["host"]: host for host in report["hosts"]}


def test_each_disruptive_host_drains_runs_and_uncordons_alone_in_plan_order(
    lab: Lab, person_caller: None
) -> None:
    plan = lab.plan(f"{NODE_2},{NODE_1}")

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert lab.steps == [
        "drain check node-1",
        "drain node-1",
        f"check {NODE_1}",
        f"run {NODE_1}",
        "uncordon node-1",
        "drain check node-2",
        "drain node-2",
        f"check {NODE_2}",
        f"run {NODE_2}",
        "uncordon node-2",
    ]
    report = json.loads(result.output)
    assert (report["result"], report["commit"], report["caller"], report["level"]) == (
        "ok",
        ORIGIN_COMMIT,
        "person",
        "full",
    )
    hosts = _hosts(result)
    assert [hosts[h]["outcome"] for h in (NODE_1, NODE_2)] == ["applied", "applied"]
    assert hosts[NODE_2]["disruptive"] == ["reboot"]
    assert len(hosts[NODE_1]["runner_idents"]) == 2
    assert not any(node.cordoned for node in lab.cluster.nodes.values())
    assert not (Path(report["folder"]) / "project").exists()


def test_apply_runs_disruptive_hosts_in_play_order_even_when_last_sorts_first(
    lab: Lab, person_caller: None
) -> None:
    """When `ansible-playbook --list-hosts` returns `node-2` before `node-1` (reverse name
    order), `plan.hosts` and `devops infra apply` run `node-2` before `node-1` (#7366)."""
    lab.process_fake.answer(
        [str(lab.bin_dir / "ansible-playbook")],
        ProcessAnswer(stdout=f"  play #1:\n    hosts (2):\n      {NODE_2}\n      {NODE_1}\n"),
    )
    plan = lab.plan(f"{NODE_2},{NODE_1}")

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert lab.steps == [
        "drain check node-2",
        "drain node-2",
        f"check {NODE_2}",
        f"run {NODE_2}",
        "uncordon node-2",
        "drain check node-1",
        "drain node-1",
        f"check {NODE_1}",
        f"run {NODE_1}",
        "uncordon node-1",
    ]


def test_a_node_that_was_cordoned_before_stays_cordoned(lab: Lab, person_caller: None) -> None:
    lab.cluster.nodes["node-3"].cordoned = True
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert lab.steps == ["drain check node-3", "drain node-3", f"check {NODE_3}", f"run {NODE_3}"]
    host = _hosts(result)[NODE_3]
    assert (host["before"]["cordoned"], host["after"]["cordoned"]) == (True, True)
    assert lab.cluster.nodes["node-3"].cordoned


@pytest.mark.parametrize("cordoned_before", [False, True], ids=["schedulable", "cordoned-before"])
def test_a_nodrain_restart_cordons_the_node_and_skips_the_drain(
    lab: Lab,
    infra_repo: Path,
    ansible_installed: Path,
    person_caller: None,
    cordoned_before: bool,
) -> None:
    """A restart of a unit that the host lists for a no-drain restart cordons the node, waits for
    Ready and the health of the nodes, and uncordons only a node that was schedulable before
    (#6338)."""
    listing = recorded_read("inventory", infra_repo)
    listing["_meta"]["hostvars"][NODE_3]["devops_infra_restart_nodrain_units"] = ["k3s-agent"]
    lab.process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(json.dumps(listing), infra_repo)
    )
    lab.cluster.reads = True
    lab.cluster.nodes["node-3"].cordoned = cordoned_before
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert "drain check node-3" not in lab.steps
    assert "drain node-3" not in lab.steps
    assert [step for step in lab.steps if not step.startswith("get ")] == [
        "cordon node-3",
        f"check {NODE_3}",
        f"run {NODE_3}",
        *([] if cordoned_before else ["uncordon node-3"]),
    ]
    after_run = lab.steps[lab.steps.index(f"run {NODE_3}") + 1 :]
    ready = after_run.index("get node node-3")
    health = after_run.index("get nodes")
    assert ready < health
    assert _hosts(result)[NODE_3]["disruptive"] == ["service-restart-nodrain:k3s-agent"]
    if cordoned_before:
        assert "uncordon node-3" not in lab.steps
        assert lab.cluster.nodes["node-3"].cordoned
    else:
        assert health < after_run.index("uncordon node-3")
        assert not lab.cluster.nodes["node-3"].cordoned


def test_a_dry_run_of_a_nodrain_host_lists_the_cordon_and_no_drain(
    lab: Lab,
    infra_repo: Path,
    ansible_installed: Path,
    person_caller: None,
) -> None:
    """A host whose disruptive classes are all no-drain restarts lists the cordon of its node,
    with no drain check and no drain (#6338)."""
    listing = recorded_read("inventory", infra_repo)
    listing["_meta"]["hostvars"][NODE_3]["devops_infra_restart_nodrain_units"] = ["k3s-agent"]
    lab.process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(json.dumps(listing), infra_repo)
    )
    plan = lab.plan(NODE_3)
    calls = len(lab.process_fake.calls)

    result = lab.apply(plan, "--dry-run")

    assert result.exit_code == 0, result.output
    assert len(lab.process_fake.calls) == calls
    assert f"EXEC the cordon of {NODE_3}" in result.output
    cordon = [
        line
        for line in result.output.splitlines()
        if line.strip().startswith("kubectl") and " cordon " in line
    ]
    assert len(cordon) == 1
    assert "only if the node was schedulable before the drain" in cordon[0]
    assert f"the fresh check of {NODE_3}, which must give its plan" in result.output
    assert f"the run of {NODE_3}" in result.output
    for skipped in (
        f"the pods of {NODE_3}",
        "the PersistentVolumeClaims",
        "the PersistentVolumes",
        f"the server dry run of the drain of {NODE_3}",
        f"the drain of {NODE_3}",
    ):
        assert skipped not in result.output


def test_the_hosts_with_no_disruptive_class_run_together_with_no_drain(
    lab: Lab, person_caller: None
) -> None:
    plan = lab.plan(f"{NODE_4},{NODE_3}")

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert lab.steps[0] == f"run {NODE_4}"
    assert lab.steps[1:3] == ["drain check node-3", "drain node-3"]
    assert "drain node-4" not in lab.steps


def test_a_fresh_check_that_differs_stops_before_the_run_of_the_host(
    lab: Lab, person_caller: None
) -> None:
    plan = lab.plan(NODE_3)

    def fewer_changes(call: ProcessCall, project: Path) -> list[dict[str, Any]]:
        events = site_events(project, limit_hosts(call))
        dropped = "Deploy K3s agent configuration file"
        return [e for e in events if (e.get("event_data") or {}).get("task") != dropped]

    lab.runs(fewer_changes)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert lab.steps == ["drain check node-3", "drain node-3", f"check {NODE_3}"]
    assert f"{NODE_3} stopped at the step fresh check" in result.output
    assert "changed tasks: the plan has Deploy K3s agent configuration file" in result.output
    assert lab.cluster.nodes["node-3"].cordoned


def test_a_plan_with_no_terminal_passes_the_fresh_check_of_its_apply_in_a_color_terminal(
    lab: Lab, person_caller: None
) -> None:
    """In a color terminal the callback puts color codes around the skip of node-3 by a false
    `when`, and the plan reads such a skip as unchecked. Every run turns the color off, so the
    fresh check equals the plan (#5352)."""
    lab.runs(terminal_events)
    plan = lab.plan(NODE_3, env={"TERM": None})

    result = lab.apply_json(plan, env={"TERM": COLOR_TERM})

    assert result.exit_code == 0, result.output
    assert lab.steps == [
        "drain check node-3",
        "drain node-3",
        f"check {NODE_3}",
        f"run {NODE_3}",
        "uncordon node-3",
    ]
    runner = str(lab.bin_dir / "ansible-runner")
    runs = [call for call in lab.process_fake.calls if call.argv[0] == runner]
    no_color = {"ANSIBLE_NOCOLOR": "True", "ANSIBLE_FORCE_COLOR": "False"}
    settings = [{name: (call.env or {}).get(name) for name in no_color} for call in runs]
    assert settings == [no_color] * 3


def test_a_task_that_changed_and_is_not_in_the_plan_stops_the_apply(
    lab: Lab, person_caller: None
) -> None:
    plan = lab.plan(f"{NODE_3},{NODE_1}")

    def one_more_change(call: ProcessCall, project: Path) -> list[dict[str, Any]]:
        events = site_events(project, limit_hosts(call))
        if is_check_run(call):
            return events
        for event in events:
            data = event.get("event_data") or {}
            if (
                event["event"] == "runner_on_ok"
                and data["task"] == "Check if K3s agent binary exists"
            ):
                data["res"]["changed"] = True
        return events

    lab.runs(one_more_change)

    result = lab.apply_json(plan)

    assert result.exit_code == 1
    hosts = _hosts(result)
    assert (hosts[NODE_1]["outcome"], hosts[NODE_3]["outcome"]) == ("applied", "stopped")
    assert hosts[NODE_3]["step"] == "run"
    assert [task["name"] for task in hosts[NODE_3]["unplanned"]] == [
        "Check if K3s agent binary exists"
    ]
    assert "uncordon node-3" not in lab.steps
    assert lab.cluster.nodes["node-3"].cordoned


def test_a_health_failure_after_a_host_stops_the_apply_and_leaves_the_node_cordoned(
    lab: Lab, person_caller: None
) -> None:
    plan = lab.plan(f"{NODE_1},{NODE_2}")

    def after(call: ProcessCall) -> None:
        if not is_check_run(call):
            lab.cluster.nodes["node-4"].ready = "False"

    answer_runs(lab.process_fake, lab.bin_dir, steps=lab.steps, after=after)

    result = lab.apply_json(plan)

    assert result.exit_code == 1
    hosts = _hosts(result)
    assert (hosts[NODE_1]["outcome"], hosts[NODE_1]["step"]) == ("stopped", "health")
    assert "node-4 is not Ready (False)" in hosts[NODE_1]["reason"]
    assert hosts[NODE_2]["outcome"] == "not run"
    assert "uncordon node-1" not in lab.steps
    assert "drain node-2" not in lab.steps
    assert lab.cluster.nodes["node-1"].cordoned


def test_the_waits_go_on_through_a_restart_of_the_api_server(lab: Lab, person_caller: None) -> None:
    """node-1 is the control plane: the API server is down for a short time after its run."""
    plan = lab.plan(NODE_1)

    def after(call: ProcessCall) -> None:
        if not is_check_run(call):
            lab.cluster.down = 3

    answer_runs(lab.process_fake, lab.bin_dir, steps=lab.steps, after=after)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert lab.steps[-1] == "uncordon node-1"


def test_a_drain_that_a_budget_blocks_stops_before_the_node_is_cordoned(
    lab: Lab, person_caller: None
) -> None:
    lab.cluster.blocked.add("node-3")
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert lab.steps == ["drain check node-3"]
    assert "global timeout reached" in result.output
    assert not lab.cluster.nodes["node-3"].cordoned


def test_apply_reaches_drain_when_only_longhorn_instance_manager_blocks_dry_run(
    lab: Lab, person_caller: None
) -> None:
    lab.cluster.drain_check_stderr["node-3"] = (
        'error when evicting pods/"instance-manager-789" -n "longhorn-system": '
        "global timeout reached: 30s\n"
    )
    plan = lab.plan(NODE_3)
    result = lab.apply(plan)
    assert result.exit_code == 0, result.output
    assert "drain node-3" in lab.steps


def test_the_drain_waits_for_the_longest_grace_period_of_a_pod_of_the_node(
    lab: Lab, person_caller: None
) -> None:
    """A pod with a grace period of 660 s makes the drain bound 720 s, above the setting of
    180 s."""
    lab.cluster.graces["node-3"] = 660
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    [drain] = [
        call.argv
        for call in lab.process_fake.calls
        if call.argv[:5] == ("kubectl", "--context", KUBE_CONTEXT, "--request-timeout=30s", "drain")
        and "--dry-run=server" not in call.argv
    ]
    assert "--timeout=720s" in drain


def test_the_workloads_that_only_the_node_can_run_are_named_and_audited(
    lab: Lab, person_caller: None
) -> None:
    """A pod whose volume only node-3 can mount is down while node-3 is cordoned; the apply goes on
    and names its workload."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    lab.cluster.pinned["node-3"] = "roadmap"
    lab.cluster.pinned["node-1"] = "other"
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    assert (
        f"Down during the apply of {NODE_3}, because only its node can run them: "
        "apps/roadmap (Deployment)"
    ) in result.output
    log = resolve_data_path(load_settings().data.audit_log_path)
    [host] = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["details"]["hosts"]
    assert host["down_during_apply"] == ["apps/roadmap (Deployment)"]


def test_a_workload_that_a_node_selector_pins_to_the_node_is_named_and_audited(
    lab: Lab, person_caller: None
) -> None:
    """A pod whose node selector matches the label of node-3 only is down while node-3 is
    cordoned; the apply goes on and names its workload."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    lab.cluster.nodes["node-3"].labels = {_GVISOR_LABEL: "true"}
    lab.cluster.extra_pods["node-3"] = [selector_pod("gvisor-app", {_GVISOR_LABEL: "true"})]
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    assert (
        f"Down during the apply of {NODE_3}, because only its node can run them: "
        "apps/gvisor-app (Deployment)"
    ) in result.output
    log = resolve_data_path(load_settings().data.audit_log_path)
    [host] = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["details"]["hosts"]
    assert host["down_during_apply"] == ["apps/gvisor-app (Deployment)"]


def test_a_cluster_that_is_not_healthy_before_refuses_the_apply(
    lab: Lab, person_caller: None
) -> None:
    plan = lab.plan(NODE_3)
    lab.cluster.nodes["node-2"].pressure = ("MemoryPressure",)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "The cluster is not healthy" in result.output
    assert "node-2 has MemoryPressure" in result.output
    assert lab.steps == []


def _node_not_ready(node: str) -> dict[str, Any]:
    """The answer of the alert query: NodeNotReady fires for `node`."""
    metric = {"alertname": "NodeNotReady", "severity": "critical", "node": node}
    return {"status": "success", "data": {"resultType": "vector", "result": [{"metric": metric}]}}


def test_the_alert_of_a_node_out_of_service_does_not_stop_the_apply(
    lab: Lab, person_caller: None, web: WebFake, config: Callable[..., Path]
) -> None:
    """node-5 is in the offline group and its NodeNotReady fires through the whole apply: the gate
    before and the wait after the host leave it out, and the report names it once (#5455)."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    config(prometheus={"url": "http://prometheus.example.com:9090"})
    web.serve(lambda request: httpx2.Response(200, json=_node_not_ready("node-5")))
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    assert result.output.count(_LEFT_OUT) == 1
    assert len(web.sent) == 3
    log = resolve_data_path(load_settings().data.audit_log_path)
    details = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["details"]
    assert details["left_out_alerts"] == [_LEFT_OUT]


def test_the_alert_of_a_node_in_service_still_refuses_the_apply(
    lab: Lab, person_caller: None, web: WebFake, config: Callable[..., Path]
) -> None:
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    web.serve(lambda request: httpx2.Response(200, json=_node_not_ready("node-2")))
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "the critical alert NodeNotReady fires" in result.output
    assert lab.steps == []


@pytest.mark.parametrize(
    ("caller", "level", "limit", "refused"),
    [
        pytest.param("agent", "none", NODE_3, "needs safe", id="agent-none"),
        pytest.param("agent", "plan", NODE_3, "needs safe", id="agent-plan"),
        pytest.param("agent", "safe", NODE_3, "needs full", id="agent-safe-disruptive"),
        pytest.param("agent", "safe", NODE_4, None, id="agent-safe-no-disruptive-class"),
        pytest.param("agent", "full", NODE_3, None, id="agent-full"),
        pytest.param("person", "none", NODE_3, None, id="person-none"),
    ],
)
def test_the_access_level_that_an_apply_needs(
    lab: Lab,
    monkeypatch: pytest.MonkeyPatch,
    person_caller: None,
    caller: str,
    level: str,
    limit: str,
    refused: str | None,
) -> None:
    plan = lab.plan(limit)
    if caller == "agent":
        monkeypatch.setenv("AI_AGENT", "claude-code_2.1.0_agent")
    calls = len(lab.process_fake.calls)

    result = lab.apply_json(plan, level=level)

    if refused is None:
        assert result.exit_code == 0, result.output
        assert json.loads(result.output)["caller"] == caller
    else:
        assert result.exit_code == 1
        assert refused in result.output
        assert "infra.repos[].agent_access" in result.output
        assert len(lab.process_fake.calls) == calls


def _edit_record(plan: dict[str, Any], change: Callable[[dict[str, Any]], None]) -> None:
    record = Path(plan["folder"]) / "plan.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    change(data)
    record.write_text(json.dumps(data), encoding="utf-8")


def test_a_plan_record_that_changed_is_refused(lab: Lab, person_caller: None) -> None:
    plan = lab.plan(NODE_3)
    _edit_record(plan, lambda data: data["hosts"][0].update(disruptive=[]))

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "the record changed after the plan" in result.output
    assert lab.steps == []


def test_a_plan_record_of_the_pinned_ansible_environment_must_be_planned_again(
    lab: Lab, person_caller: None
) -> None:
    """A plan record from before #4363 names the ansible-core version of the pinned install. The
    record does not read now, so the apply refuses it and asks for a new plan; it never runs."""
    plan = lab.plan(NODE_3)
    _edit_record(plan, lambda data: data.update(ansible_core="2.0.0"))

    result = lab.apply(plan)

    assert (result.exit_code, "Plan again." in " ".join(result.output.split()), lab.steps) == (
        1,
        True,
        [],
    )


def test_a_plan_older_than_the_limit_is_refused(
    lab: Lab, clock: ClockFake, person_caller: None
) -> None:
    plan = lab.plan(NODE_3)
    clock.shift(25 * 3600)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "more than 24 hours ago (infra.plan_max_age_hours)" in result.output


def test_another_limit_than_the_plan_is_refused(lab: Lab, person_caller: None) -> None:
    plan = lab.plan(NODE_3)

    result = lab.apply({**plan, "limit": NODE_4})

    assert result.exit_code == 1
    assert f"The limit of the plan {plan['id']} is {NODE_3}, not {NODE_4}" in result.output


def test_a_commit_that_origin_does_not_hold_is_refused(
    lab: Lab, infra_repo: Path, person_caller: None
) -> None:
    plan = lab.plan(NODE_3)
    lab.process_fake.answer(
        git_command(infra_repo, "merge-base", "--is-ancestor"), ProcessAnswer(returncode=1)
    )

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert f"The remote origin holds no commit {ORIGIN_COMMIT}" in result.output
    assert not any("archive" in call.argv for call in lab.process_fake.calls[-3:])


def test_an_agent_with_host_key_checks_off_is_refused(
    lab: Lab, infra_repo: Path, ansible_installed: Path, agent_caller: None
) -> None:
    plan = lab.plan(NODE_3)
    listing = recorded_read("inventory", infra_repo)
    listing["_meta"]["hostvars"][NODE_3]["ansible_ssh_common_args"] = "-o StrictHostKeyChecking=no"
    lab.process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(json.dumps(listing), infra_repo)
    )

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "An agent apply needs host key checks on" in result.output
    assert "StrictHostKeyChecking=no" in result.output
    assert lab.steps == []


@pytest.mark.parametrize(("state", "exit_code"), [("open", 0), ("closed", 1)])
def test_an_agent_applies_the_head_of_a_pull_request_only_while_it_is_open(
    lab: Lab,
    infra_repo: Path,
    github_api: GitHubApiFake,
    agent_caller: None,
    state: str,
    exit_code: int,
) -> None:
    lab.process_fake.answer(
        git_command(infra_repo, "rev-parse", "--verify"), ProcessAnswer(stdout=f"{_PR_COMMIT}\n")
    )
    plan = lab.plan(NODE_3, "--ref", "pull/19/head")
    lab.process_fake.answer(
        git_command(infra_repo, "merge-base", "--is-ancestor"), ProcessAnswer(returncode=1)
    )
    github_api.route(
        "GET",
        f"https://api.github.com/repos/{REPO}/pulls/19",
        github_json({"state": state, "head": {"sha": _PR_COMMIT, "ref": "fix/k3s"}}),
    )

    result = lab.apply(plan)

    assert result.exit_code == exit_code, result.output
    if exit_code:
        assert "Pull request 19 is closed" in result.output
        assert lab.steps == []


def test_an_agent_cannot_apply_a_commit_of_another_branch(
    lab: Lab, infra_repo: Path, agent_caller: None
) -> None:
    plan = lab.plan(NODE_3, "--ref", "fix/k3s")

    def holds(call: ProcessCall) -> ProcessAnswer:
        return ProcessAnswer(returncode=1 if call.argv[-1] == "refs/remotes/origin/HEAD" else 0)

    lab.process_fake.answer(git_command(infra_repo, "merge-base", "--is-ancestor"), holds)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "An agent applies only a commit of the default branch" in result.output


def test_an_agent_stops_before_its_own_pod_node_and_uncordons_nothing(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NODE_NAME", "node-2")
    plan = lab.plan(f"{NODE_1},{NODE_2}")

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    assert lab.steps == [
        "drain check node-1",
        "drain node-1",
        f"check {NODE_1}",
        f"run {NODE_1}",
        "uncordon node-1",
    ]
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert "node-2.example.com (node-2) is its pod node" in report["reason"]
    assert "Run devops infra apply on a workstation" in report["reason"]
    hosts = _hosts(result)
    assert hosts[NODE_1]["outcome"] == "applied"
    assert hosts[NODE_2]["outcome"] == "stopped"
    assert hosts[NODE_2]["step"] == "drain check"
    assert not lab.cluster.nodes["node-2"].cordoned


def _clear_pod_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the environment that names the pod of the process, so the environment of the test
    runner decides nothing."""
    for name in ("NODE_NAME", "POD_NAME", "HOSTNAME", "POD_NAMESPACE"):
        monkeypatch.delenv(name, raising=False)


def test_an_agent_stops_at_drain_check_when_the_first_read_of_the_node_has_a_problem(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The agent guard reads the node one time before any change, and stops the host with the read
    problem as the reason when that read fails, even when the next read would succeed (#11297)."""
    _clear_pod_env(monkeypatch)
    lab.cluster.failing_node_reads["node-2"] = 1
    lab.cluster.reads = True
    plan = lab.plan(NODE_2)

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert 'the read of node "node-2" failed' in report["reason"]
    assert lab.cluster.failing_node_reads["node-2"] == 0
    assert [step for step in lab.steps if not step.startswith("get ")] == []
    stopped = _hosts(result)[NODE_2]
    assert (stopped["outcome"], stopped["step"]) == ("stopped", "drain check")
    assert 'the read of node "node-2" failed' in stopped["reason"]
    assert not lab.cluster.nodes["node-2"].cordoned


def test_the_node_read_of_a_host_with_no_drain_stops_at_cordon(
    lab: Lab,
    infra_repo: Path,
    ansible_installed: Path,
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A host whose disruptive classes are all no-drain restarts stops at the step cordon when the
    read of its node has a problem, and changes no node (#11297)."""
    _clear_pod_env(monkeypatch)
    listing = recorded_read("inventory", infra_repo)
    listing["_meta"]["hostvars"][NODE_3]["devops_infra_restart_nodrain_units"] = ["k3s-agent"]
    lab.process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(json.dumps(listing), infra_repo)
    )
    lab.cluster.failing_node_reads["node-3"] = 1
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert 'the read of node "node-3" failed' in report["reason"]
    stopped = _hosts(result)[NODE_3]
    assert (stopped["outcome"], stopped["step"]) == ("stopped", "cordon")
    assert [step for step in lab.steps if not step.startswith("get ")] == []
    assert not lab.cluster.nodes["node-3"].cordoned


def test_the_control_plane_guard_judges_the_document_of_the_one_read(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control-plane guard uses the document of the single read of the node, so the apply
    reads that node one time only (#11297)."""
    from devops_cli.config.constants import CONST_K8S_CONTROL_PLANE_LABEL

    _clear_pod_env(monkeypatch)
    lab.cluster.nodes["node-2"].labels[CONST_K8S_CONTROL_PLANE_LABEL] = ""
    lab.cluster.reads = True
    plan = lab.plan(NODE_2)

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert f"{NODE_2} (node-2) is the control-plane node" in report["reason"]
    stopped = _hosts(result)[NODE_2]
    assert (stopped["outcome"], stopped["step"]) == ("stopped", "drain check")
    assert [step for step in lab.steps if step.startswith("get node ")] == ["get node node-2"]
    assert [step for step in lab.steps if not step.startswith("get ")] == []
    assert not lab.cluster.nodes["node-2"].cordoned


def test_an_agent_stops_at_drain_check_when_the_read_of_its_pod_has_a_problem(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed read of the pod of the process stops the agent apply, and is not the answer that
    the process runs in no pod (#11297)."""
    _clear_pod_env(monkeypatch)
    monkeypatch.setenv("HOSTNAME", "apply-pod")
    lab.cluster.failing = {"pod"}
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert 'the read of "pod" failed' in report["reason"]
    assert [step for step in lab.steps if not step.startswith("get ")] == []
    stopped = _hosts(result)[NODE_3]
    assert (stopped["outcome"], stopped["step"]) == ("stopped", "drain check")
    assert 'the read of "pod" failed' in stopped["reason"]
    assert not lab.cluster.nodes["node-3"].cordoned


@pytest.mark.parametrize(
    ("stderr", "exit_code", "outcome", "step", "steps"),
    [
        pytest.param(
            'Error from server (Forbidden): pods "apply-pod" is forbidden: User "runner" cannot '
            'get resource "pods" in API group "" in the namespace "devops": RBAC: '
            'clusterrole.rbac.authorization.k8s.io "pod-reader" not found\n',
            1,
            "stopped",
            "drain check",
            [],
            id="forbidden-with-a-missing-role",
        ),
        pytest.param(
            'Error from server (NotFound): pods "apply-pod" not found\n',
            0,
            "applied",
            None,
            [
                "drain check node-3",
                "drain node-3",
                f"check {NODE_3}",
                f"run {NODE_3}",
                "uncordon node-3",
            ],
            id="no-such-pod",
        ),
    ],
)
def test_an_agent_goes_on_only_when_the_cluster_does_not_have_its_pod(
    lab: Lab,
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    stderr: str,
    exit_code: int,
    outcome: str,
    step: str | None,
    steps: list[str],
) -> None:
    """A refused pod read whose error text names a missing role stops the agent before any change;
    the error text that names its own pod as absent lets it go on (#11297)."""
    _clear_pod_env(monkeypatch)
    monkeypatch.setenv("HOSTNAME", "apply-pod")
    lab.process_fake.answer(
        kubectl_argv(KUBE_CONTEXT, "get", "pod", "apply-pod"),
        ProcessAnswer(returncode=1, stderr=stderr),
    )
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == exit_code, result.output
    applied = _hosts(result)[NODE_3]
    assert (applied["outcome"], applied["step"]) == (outcome, step)
    assert lab.steps == steps


@pytest.mark.parametrize(
    "hostname",
    [pytest.param(None, id="no-pod"), pytest.param("docker-container-runner", id="unknown-pod")],
)
def test_an_agent_in_no_pod_still_passes_the_guards(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch, hostname: str | None
) -> None:
    """An agent that runs in no pod, or in a pod that the cluster does not hold, passes the
    own-node guard and drains the node of the host (#11297)."""
    _clear_pod_env(monkeypatch)
    if hostname is not None:
        monkeypatch.setenv("HOSTNAME", hostname)
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert "drain check node-3" in lab.steps
    assert lab.cluster.nodes["node-3"].cordoned is False


def test_an_agent_stops_before_the_node_of_the_pod_that_the_pod_read_gives(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pod read gives the node of the pod of the process, so the apply stops before the
    disruptive host on that node (#11297)."""
    _clear_pod_env(monkeypatch)
    monkeypatch.setenv("HOSTNAME", "apply-pod")
    monkeypatch.setenv("POD_NAMESPACE", "devops")
    lab.cluster.pod_nodes["apply-pod"] = "node-3"
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert f"{NODE_3} (node-3) is its pod node" in report["reason"]
    stopped = _hosts(result)[NODE_3]
    assert (stopped["outcome"], stopped["step"]) == ("stopped", "drain check")
    assert [step for step in lab.steps if not step.startswith("get ")] == []
    assert not lab.cluster.nodes["node-3"].cordoned


@pytest.mark.parametrize(
    ("host", "node", "disruptive"),
    [
        pytest.param(NODE_1, "node-1", ["service-restart:demo"], id="drain"),
        pytest.param(NODE_2, "node-2", ["reboot"], id="reboot"),
    ],
)
def test_an_agent_stops_before_a_drain_or_a_reboot_of_the_control_plane_node(
    lab: Lab,
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    host: str,
    node: str,
    disruptive: list[str],
) -> None:
    """An agent at full stops before a control-plane host whose plan drains or reboots it, and
    changes no node (#7441)."""
    from devops_cli.config.constants import CONST_K8S_CONTROL_PLANE_LABEL

    monkeypatch.setenv("HOSTNAME", "docker-container-runner")
    lab.cluster.nodes[node].labels[CONST_K8S_CONTROL_PLANE_LABEL] = ""
    plan = lab.plan(host)

    result = lab.apply_json(plan)

    assert result.exit_code == 1, result.output
    assert lab.steps == []
    report = json.loads(result.output)
    assert report["result"] == "stopped"
    assert f"{host} ({node}) is the control-plane node" in report["reason"]
    assert "only with a no-drain restart (service-restart-nodrain:<unit>)" in report["reason"]
    assert "Run devops infra apply on a workstation" in report["reason"]
    stopped = _hosts(result)[host]
    assert (stopped["outcome"], stopped["step"], stopped["disruptive"]) == (
        "stopped",
        "drain check",
        disruptive,
    )
    assert not lab.cluster.nodes[node].cordoned


def test_a_person_drains_a_node_that_stops_an_agent(
    lab: Lab, person_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The two agent guards stop no person: a control-plane node that is also the node of the pod
    of the process is drained and changed (#11297)."""
    from devops_cli.config.constants import CONST_K8S_CONTROL_PLANE_LABEL

    monkeypatch.setenv("NODE_NAME", "node-3")
    lab.cluster.nodes["node-3"].labels[CONST_K8S_CONTROL_PLANE_LABEL] = ""
    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert _hosts(result)[NODE_3]["outcome"] == "applied"
    assert "drain node-3" in lab.steps


def _plan_nodrain_control_plane(
    lab: Lab, infra_repo: Path, ansible_installed: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    """Make node-1 the control-plane node, list its demo unit for a no-drain restart, and plan
    node-1: its one disruptive class is service-restart-nodrain:demo."""
    from devops_cli.config.constants import CONST_K8S_CONTROL_PLANE_LABEL

    monkeypatch.setenv("HOSTNAME", "docker-container-runner")
    listing = recorded_read("inventory", infra_repo)
    listing["_meta"]["hostvars"][NODE_1]["devops_infra_restart_nodrain_units"] = ["demo"]
    lab.process_fake.answer(
        [str(ansible_installed / "ansible-inventory")], in_export(json.dumps(listing), infra_repo)
    )
    lab.cluster.nodes["node-1"].labels[CONST_K8S_CONTROL_PLANE_LABEL] = ""
    return lab.plan(NODE_1)


def test_an_agent_at_full_applies_a_nodrain_restart_of_the_control_plane_node(
    lab: Lab,
    infra_repo: Path,
    ansible_installed: Path,
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A control-plane host whose disruptive classes are all no-drain restarts, such as the k3s
    restart of a server node, is cordoned, changed and settled by an agent at full, as for a
    person (#7441)."""
    plan = _plan_nodrain_control_plane(lab, infra_repo, ansible_installed, monkeypatch)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    assert lab.steps == ["cordon node-1", f"check {NODE_1}", f"run {NODE_1}", "uncordon node-1"]
    report = json.loads(result.output)
    assert (report["result"], report["caller"], report["level"]) == ("ok", "agent", "full")
    applied = _hosts(result)[NODE_1]
    assert (applied["outcome"], applied["disruptive"]) == (
        "applied",
        ["service-restart-nodrain:demo"],
    )
    assert not lab.cluster.nodes["node-1"].cordoned


def test_an_agent_at_safe_is_refused_a_nodrain_restart_of_the_control_plane_node(
    lab: Lab,
    infra_repo: Path,
    ansible_installed: Path,
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A no-drain restart is a disruptive class, so an agent below full is refused before any
    process starts, on a control-plane node too (#7441)."""
    plan = _plan_nodrain_control_plane(lab, infra_repo, ansible_installed, monkeypatch)
    calls = len(lab.process_fake.calls)

    result = lab.apply(plan, level="safe")

    assert result.exit_code == 1
    assert "needs full" in result.output
    assert "infra.repos[].agent_access" in result.output
    assert len(lab.process_fake.calls) == calls
    assert not lab.cluster.nodes["node-1"].cordoned


def test_the_audit_record_holds_each_field_and_no_secret(
    lab: Lab, ssh_key_dir: Path, agent_caller: None
) -> None:
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    plan = lab.plan(NODE_3)

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    log = resolve_data_path(load_settings().data.audit_log_path)
    text = log.read_text(encoding="utf-8")
    record = json.loads(text.splitlines()[-1])
    assert (record["command"], record["status"]) == ("infra.apply", "ok")
    details = record["details"]
    assert set(details) == {
        "id",
        "caller",
        "tool",
        "level",
        "repo",
        "commit",
        "ref",
        "plan_id",
        "playbook",
        "limit",
        "tags",
        "result",
        "reason",
        "hosts",
        "left_out_alerts",
        "duration_seconds",
    }
    assert (details["caller"], details["tool"], details["level"], details["plan_id"]) == (
        "agent",
        "claude_code",
        "full",
        plan["id"],
    )
    assert details["id"] == json.loads(result.output)["id"]
    [host] = details["hosts"]
    assert (host["host"], host["disruptive"], host["outcome"]) == (
        NODE_3,
        ["service-restart:k3s-agent"],
        "applied",
    )
    assert len(host["runner_idents"]) == 2
    assert SSH_KEY_NAME not in text
    assert str(ssh_key_dir) not in text


def test_a_refusal_writes_an_audit_record(lab: Lab, agent_caller: None) -> None:
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    plan = lab.plan(NODE_3)

    result = lab.apply(plan, level="plan")

    assert result.exit_code == 1
    log = resolve_data_path(load_settings().data.audit_log_path)
    record = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert (record["status"], record["details"]["result"]) == ("refused", "refused")
    assert "needs safe" in record["details"]["reason"]


def test_a_person_who_says_no_changes_nothing(lab: Lab, person_caller: None) -> None:
    plan = lab.plan(NODE_3)
    calls = len(lab.process_fake.calls)

    result = lab.cli(
        "infra", "apply", REPO, PLAYBOOK, "--plan", plan["id"], "--limit", NODE_3, input="n\n"
    )

    assert result.exit_code == 1
    assert "was not approved" in result.output
    assert len(lab.process_fake.calls) == calls


def test_the_table_names_each_host_with_its_node_and_memory(lab: Lab, person_caller: None) -> None:
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0] == f"Apply of {REPO}: {PLAYBOOK} at {ORIGIN_COMMIT} (plan {plan['id']})"
    row = next(line for line in lines if line.strip().startswith(NODE_3))
    assert "node-3" in row
    assert "no -> no" in row
    assert "16.0 / 15.0" in row
    assert any(line.startswith("Apply ") and ": ok, in " in line for line in lines)


def test_the_dry_run_shows_each_together_host_as_its_own_term(
    lab: Lab, person_caller: None
) -> None:
    def no_restart(call: ProcessCall, project: Path) -> list[dict[str, Any]]:
        events = site_events(project, limit_hosts(call))
        dropped = "Restart the demo unit"
        return [e for e in events if (e.get("event_data") or {}).get("task") != dropped]

    lab.runs(no_restart)
    plan = lab.plan(f"{NODE_1},{NODE_4}")
    assert not [host["disruptive"] for host in plan["hosts"] if host["disruptive"]]
    calls = len(lab.process_fake.calls)

    result = lab.apply(plan, "--dry-run")

    assert result.exit_code == 0, result.output
    assert len(lab.process_fake.calls) == calls
    assert f"--limit '{NODE_1},{NODE_4},!<offline group>'" in result.output


def test_the_together_run_names_each_host_as_its_own_term(lab: Lab, person_caller: None) -> None:
    def no_restart(call: ProcessCall, project: Path) -> list[dict[str, Any]]:
        events = site_events(project, limit_hosts(call))
        dropped = "Restart the demo unit"
        return [e for e in events if (e.get("event_data") or {}).get("task") != dropped]

    lab.runs(no_restart)
    plan = lab.plan(f"{NODE_1},{NODE_4}")
    assert not [host["disruptive"] for host in plan["hosts"] if host["disruptive"]]

    result = lab.apply_json(plan)

    assert result.exit_code == 0, result.output
    runner = str(lab.bin_dir / "ansible-runner")
    runs = [call for call in lab.process_fake.calls if call.argv[0] == runner]
    limit = runs[0].argv[runs[0].argv.index("--limit") + 1]
    assert limit == f"{NODE_1},{NODE_4},!offline"
    assert lab.steps[0] == f"run {NODE_1},{NODE_4}"


def test_dry_run_starts_no_process(
    lab: Lab,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    person_caller: None,
    snapshot: SnapshotAssertion,
) -> None:
    """An agent at level none may run a dry run: it reaches no host."""
    plan = lab.plan(f"{NODE_4},{NODE_3}")
    lab.write_entry("none")
    monkeypatch.setenv("AI_AGENT", "claude-code_2.1.0_agent")
    calls = len(lab.process_fake.calls)

    result = lab.cli(
        "infra",
        "apply",
        REPO,
        PLAYBOOK,
        "--plan",
        plan["id"],
        "--limit",
        plan["limit"],
        "--dry-run",
    )

    assert result.exit_code == 0, result.output
    assert len(lab.process_fake.calls) == calls
    shown = result.output.replace(str(tmp_path), "<tmp>").replace(plan["id"], "<plan id>")
    assert shown == snapshot


def test_a_single_instance_cnpg_cluster_opens_window_and_is_audited(
    lab: Lab, person_caller: None
) -> None:
    c = FakeCNPGCluster(
        "llm-gateway-db",
        "llm",
        "node-3",
        instances=1,
        tracking_id="llm:postgresql.cnpg.io/Cluster:llm/llm-gateway-db",
    )
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    assert "patch llm-gateway-db open" in lab.steps
    assert "patch llm-gateway-db close" in lab.steps
    open_idx = lab.steps.index("patch llm-gateway-db open")
    check_idx = lab.steps.index("drain check node-3")
    uncordon_idx = lab.steps.index("uncordon node-3")
    close_idx = lab.steps.index("patch llm-gateway-db close")
    assert open_idx < check_idx
    assert uncordon_idx < close_idx

    assert (
        f"Down during the maintenance window of {NODE_3}: llm/llm-gateway-db (Cluster)"
        in result.output
    )

    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    log = resolve_data_path(load_settings().data.audit_log_path)
    [host] = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["details"]["hosts"]
    assert "llm/llm-gateway-db (Cluster)" in host["down_during_apply"]
    assert host["down_during_window"] == ["llm/llm-gateway-db (Cluster)"]


def test_a_two_instance_cnpg_cluster_gets_no_window(lab: Lab, person_caller: None) -> None:
    c = FakeCNPGCluster("shared-db", "db", "node-3", instances=2)
    lab.cluster.cnpg_clusters = {"shared-db": c}
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    assert "patch shared-db open" not in lab.steps
    assert "patch shared-db close" not in lab.steps


def test_repo_agent_access_below_full_gets_no_window(lab: Lab, person_caller: None) -> None:
    c = FakeCNPGCluster("llm-gateway-db", "llm", "node-3", instances=1)
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    plan = lab.plan(NODE_3)

    result = lab.apply(plan, level="safe")

    assert result.exit_code == 1
    assert "patch llm-gateway-db open" not in lab.steps
    assert "global timeout reached" in result.output


def test_an_unhealthy_cnpg_cluster_after_window_stops_the_apply(
    lab: Lab, person_caller: None
) -> None:
    c = FakeCNPGCluster("llm-gateway-db", "llm", "node-3", instances=1)
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}

    def corrupt_phase(call: ProcessCall) -> None:
        c.phase = "Setting up primary"

    lab.runs(site_events)
    answer_runs(lab.process_fake, lab.bin_dir, steps=lab.steps, after=corrupt_phase)
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "llm/llm-gateway-db is not healthy (Setting up primary)" in result.output
    assert f"{NODE_3} stopped at the step health" in result.output


def test_an_argocd_application_with_self_heal_and_no_ignore_differences_refuses_the_host(
    lab: Lab, person_caller: None
) -> None:
    c = FakeCNPGCluster(
        "llm-gateway-db",
        "llm",
        "node-3",
        instances=1,
        tracking_id="llm:postgresql.cnpg.io/Cluster:llm/llm-gateway-db",
    )
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    lab.cluster.applications["llm"] = {
        "spec": {
            "syncPolicy": {"automated": {"selfHeal": True}},
            "ignoreDifferences": [],
        }
    }
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert (
        "The Argo CD Application llm has selfHeal on and would revert spec.nodeMaintenanceWindow "
        "on llm/llm-gateway-db. Add an ignoreDifferences entry for /spec/nodeMaintenanceWindow to llm."
        in result.output
    )
    assert "patch llm-gateway-db open" not in lab.steps
    assert "drain check node-3" not in lab.steps


def test_a_cnpg_cluster_with_field_in_git_refuses_the_host(
    lab: Lab, infra_repo: Path, person_caller: None
) -> None:
    manifest = infra_repo / "k8s" / "llm" / "db.yaml"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        "apiVersion: postgresql.cnpg.io/v1\nkind: Cluster\nmetadata:\n  name: llm-gateway-db\n"
        "spec:\n  nodeMaintenanceWindow:\n    inProgress: true\n",
        encoding="utf-8",
    )
    answer_default_branch(lab.process_fake, infra_repo)
    c = FakeCNPGCluster("llm-gateway-db", "llm", "node-3", instances=1)
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert (
        "llm/llm-gateway-db sets spec.nodeMaintenanceWindow in git. Remove it before you apply."
        in result.output
    )
    assert "patch llm-gateway-db open" not in lab.steps
    assert "drain check node-3" not in lab.steps


def test_cnpg_patch_open_failure_stops_the_host(lab: Lab, person_caller: None) -> None:
    c = FakeCNPGCluster("llm-gateway-db", "llm", "node-3", instances=1)
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    lab.cluster.patch_error = "patch open failed: connection reset"
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "patch open failed: connection reset" in result.output
    assert f"{NODE_3} stopped at the step drain check" in result.output


def test_cnpg_patch_close_failure_stops_the_host(lab: Lab, person_caller: None) -> None:
    c = FakeCNPGCluster("llm-gateway-db", "llm", "node-3", instances=1)
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    lab.cluster.patch_close_error = "patch close failed: connection reset"
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert "patch close failed: connection reset" in result.output
    assert f"{NODE_3} stopped at the step health" in result.output


def _capture_job_results(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    from devops_cli.roadmap import job_result

    calls: list[dict[str, Any]] = []

    def fake_log(job: Any, repo: str, item: int | None, result: str, **kwargs: Any) -> None:
        calls.append({"job": job, "repo": repo, "item": item, "result": result, **kwargs})

    monkeypatch.setattr(job_result, "log_job_result", fake_log)
    return calls


def test_apply_ok_logs_one_infra_apply_result_line(
    lab: Lab, person_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An apply that ends ok logs one `infra_apply` result line with playbook, counts and no host (#8500)."""
    from devops_cli.roadmap.job_result import RoadmapJob

    calls = _capture_job_results(monkeypatch)
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 0, result.output
    assert len(calls) == 1
    call = calls[0]
    assert (call["job"], call["repo"], call["item"], call["result"]) == (
        RoadmapJob.INFRA_APPLY,
        REPO,
        None,
        "applied",
    )
    assert set(call["counts"]) >= {"hosts", "changed", "retries"}
    assert call["counts"]["hosts"] == 1
    assert call["names"] == {"playbook": PLAYBOOK}
    assert NODE_3 not in repr(call)


def test_apply_stopped_logs_failed_infra_apply_result_line(
    lab: Lab, person_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An apply that stops logs `infra_apply` with result `failed` (#8500)."""
    from devops_cli.roadmap.job_result import RoadmapJob

    calls = _capture_job_results(monkeypatch)
    c = FakeCNPGCluster("llm-gateway-db", "llm", "node-3", instances=1)
    lab.cluster.cnpg_clusters = {"llm-gateway-db": c}
    lab.cluster.patch_open_error = None
    lab.cluster.patch_error = "patch open failed: connection reset"
    plan = lab.plan(NODE_3)

    result = lab.apply(plan)

    assert result.exit_code == 1
    assert len(calls) == 1
    assert (calls[0]["job"], calls[0]["result"]) == (RoadmapJob.INFRA_APPLY, "failed")


def test_apply_refused_logs_failed_infra_apply_result_line(
    lab: Lab, agent_caller: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refused apply (access guard) logs `infra_apply` with result `failed` (#8500)."""
    from devops_cli.roadmap.job_result import RoadmapJob

    calls = _capture_job_results(monkeypatch)
    plan = lab.plan(NODE_1)

    result = lab.apply(plan, level="safe")

    assert result.exit_code == 1
    assert len(calls) == 1
    assert (calls[0]["job"], calls[0]["result"]) == (RoadmapJob.INFRA_APPLY, "failed")
