"""SSH host-key scanning for infra Ansible runs and infra pod mount contracts (#9624)."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

import celpy
import pytest
import yaml
from celpy.adapter import json_to_cel

from devops_cli.config.defaults import DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS
from devops_cli.exceptions.infra import InfraReadError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.infra.ansible_facts import AnsibleInventory
from devops_cli.infra.host_keys import write_known_hosts
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.infra import (
    KUBE_CONTEXT,
    FakeCluster,
    FakeNode,
    answer_default_branch,
    answer_runner,
    answer_runs,
    in_export,
    recorded_read,
)

REPO_ROOT = Path(__file__).parents[2]
POLICY_PATH = REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
CRONJOB_RUNNER_PATH = REPO_ROOT / "k8s" / "devops" / "runner-sizes" / "base" / "cronjob-runner.yaml"
INFRA_DRIFT_PATH = REPO_ROOT / "k8s" / "devops" / "workflowtemplate-infra-drift.yaml"
REPO = "example-org/infra"
PLAYBOOK = "ansible/playbooks/03_k3s.yaml"
KEY_1 = "node-1.example.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINode1Key"
KEY_2 = "node-2.example.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINode2Key"
OTHER_KEY = "bastion.example.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOtherKey"
STALE_KEY_1 = "node-1.example.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIStaleKey"


def _inventory(*hosts: str) -> AnsibleInventory:
    return AnsibleInventory(
        groups={"all": tuple(hosts)},
        hostvars={host: {} for host in hosts},
    )


def test_write_known_hosts_writes_key_with_mode_0600(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`write_known_hosts` writes the scanned host key to `known_hosts` with mode 0600."""
    process_fake.answer(["ssh-keyscan"], ProcessAnswer(stdout=f"{KEY_1}\n"))
    target = tmp_path / ".ssh" / "known_hosts"

    written = write_known_hosts(_inventory("node-1.example.com"), known_hosts=target)

    assert written == target
    assert target.read_text(encoding="utf-8") == f"{KEY_1}\n"
    assert oct(target.stat().st_mode & 0o777) == oct(0o600)


def test_write_known_hosts_raises_and_writes_no_file_when_keyscan_prints_nothing(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """An empty `ssh-keyscan` response (even with exit 0) raises `InfraReadError` naming the host
    and writes no `known_hosts` file."""
    process_fake.answer(["ssh-keyscan"], ProcessAnswer(returncode=0, stdout=""))
    target = tmp_path / ".ssh" / "known_hosts"

    with pytest.raises(InfraReadError, match=r"node-1\.example\.com"):
        write_known_hosts(_inventory("node-1.example.com"), known_hosts=target)

    assert not target.exists()


def test_write_known_hosts_raises_and_writes_no_file_on_nonzero_exit(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A failing `ssh-keyscan` exits without writing `known_hosts` and names the host."""
    process_fake.answer(["ssh-keyscan"], ProcessAnswer(returncode=1, stderr="connection refused\n"))
    target = tmp_path / ".ssh" / "known_hosts"

    with pytest.raises(InfraReadError, match=r"node-1\.example\.com"):
        write_known_hosts(_inventory("node-1.example.com"), known_hosts=target)

    assert not target.exists()


def test_write_known_hosts_passes_each_inventory_host_and_no_other(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The scan passes the two hosts of the inventory to `ssh-keyscan` and no other host."""
    scanned_hosts: list[str] = []

    def answer(call: ProcessCall) -> ProcessAnswer:
        host = call.argv[-1]
        scanned_hosts.append(host)
        return ProcessAnswer(stdout=f"{host} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKey\n")

    process_fake.answer(["ssh-keyscan"], answer)
    target = tmp_path / ".ssh" / "known_hosts"

    write_known_hosts(_inventory("node-1.example.com", "node-2.example.com"), known_hosts=target)

    assert scanned_hosts == ["node-1.example.com", "node-2.example.com"]


def test_write_known_hosts_bounds_keyscan_with_ansible_read_timeout(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Each `ssh-keyscan` subprocess call uses `DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS`."""
    process_fake.answer(["ssh-keyscan"], ProcessAnswer(stdout=f"{KEY_1}\n"))
    target = tmp_path / ".ssh" / "known_hosts"

    write_known_hosts(_inventory("node-1.example.com"), known_hosts=target)

    [call] = [c for c in process_fake.calls if c.argv[0] == "ssh-keyscan"]
    assert call.timeout == DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS
    assert "-T" in call.argv
    assert call.argv[call.argv.index("-T") + 1] == str(
        int(DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS)
    )


def test_write_known_hosts_keeps_other_hosts_and_replaces_stale_scanned_host_once(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Lines for hosts outside the inventory stay, and a stale line for a scanned host is replaced
    by the new key exactly once."""
    target = tmp_path / ".ssh" / "known_hosts"
    target.parent.mkdir(parents=True)
    target.write_text(f"{OTHER_KEY}\n{STALE_KEY_1}\n", encoding="utf-8")
    process_fake.answer(["ssh-keyscan"], ProcessAnswer(stdout=f"{KEY_1}\n"))

    write_known_hosts(_inventory("node-1.example.com"), known_hosts=target)

    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines == [OTHER_KEY, KEY_1]


def test_write_known_hosts_handles_custom_port_comments_markers_and_empty_inventory(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Custom SSH ports pass `-p <port>`, invalid port strings fall back to 22, comment and
    `@cert-authority` lines are preserved/matched, and an empty inventory skips scanning."""
    target = tmp_path / ".ssh" / "known_hosts"
    target.parent.mkdir(parents=True)
    target.write_text(
        "# comment line\n"
        "@cert-authority [192.0.2.10]:2222 ssh-ed25519 AAAAC3OldCert\n"
        "@marker\n"
        f"{OTHER_KEY}\n",
        encoding="utf-8",
    )
    inv = AnsibleInventory(
        groups={"all": ("node-a.example.com", "node-b.example.com")},
        hostvars={
            "node-a.example.com": {"ansible_host": "192.0.2.10", "ansible_port": "2222"},
            "node-b.example.com": {"ansible_host": "192.0.2.11", "ansible_port": "badport"},
        },
    )

    def answer(call: ProcessCall) -> ProcessAnswer:
        host = call.argv[-1]
        if "-p" in call.argv:
            port = call.argv[call.argv.index("-p") + 1]
            return ProcessAnswer(stdout=f"# banner\n[{host}]:{port} ssh-ed25519 AAAAC3PortKey\n")
        return ProcessAnswer(stdout=f"{host} ssh-ed25519 AAAAC3DefaultPortKey\n")

    process_fake.answer(["ssh-keyscan"], answer)
    write_known_hosts(inv, known_hosts=target)

    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines == [
        "# comment line",
        "@marker",
        OTHER_KEY,
        "[192.0.2.10]:2222 ssh-ed25519 AAAAC3PortKey",
        "192.0.2.11 ssh-ed25519 AAAAC3DefaultPortKey",
    ]

    empty_target = tmp_path / ".ssh" / "empty_known_hosts"
    assert write_known_hosts(_inventory(), known_hosts=empty_target) == empty_target
    assert not empty_target.exists()


def test_write_known_hosts_keeps_the_lines_of_a_host_that_the_run_does_not_need(
    tmp_path: Path, process_fake: ProcessFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A host outside `needed` that refuses or does not answer in time stops nothing. Its old lines
    stay, and a warning names it (#11572)."""
    answers = {
        "node-1.example.com": ProcessAnswer(stdout=f"{KEY_1}\n"),
        "node-2.example.com": ProcessAnswer(returncode=1, stderr="connection refused\n"),
        "node-3.example.com": ProcessAnswer(side_effect=TimeoutExpired("ssh-keyscan", 120)),
    }
    process_fake.answer(["ssh-keyscan"], lambda call: answers[call.argv[-1]])
    target = tmp_path / ".ssh" / "known_hosts"
    target.parent.mkdir(parents=True)
    target.write_text(f"{STALE_KEY_1}\n{KEY_2}\n", encoding="utf-8")

    write_known_hosts(_inventory(*answers), needed=["node-1.example.com"], known_hosts=target)

    assert target.read_text(encoding="utf-8").splitlines() == [KEY_2, KEY_1]
    named = [name for name in answers if name in caplog.text]
    assert named == ["node-2.example.com", "node-3.example.com"]


def test_write_known_hosts_names_a_needed_host_that_does_not_answer_in_time(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    process_fake.answer(
        ["ssh-keyscan"], ProcessAnswer(side_effect=TimeoutExpired("ssh-keyscan", 120))
    )
    target = tmp_path / ".ssh" / "known_hosts"

    with pytest.raises(InfraReadError, match=r"node-1\.example\.com"):
        write_known_hosts(_inventory("node-1.example.com"), known_hosts=target)

    assert not target.exists()


@pytest.fixture
def infra_commands(
    infra_repo: Path,
    ansible_installed: Path,
    ssh_key_dir: Path,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    clock: Any,
    person_caller: None,
) -> None:
    """Answer what `devops infra plan` and `devops infra apply` read for a play on each in-service
    host of the recorded inventory, `node-1` to `node-4`. Each host gives a key."""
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
    process_fake.answer(
        [str(ansible_installed / "ansible-config")],
        in_export(json.dumps(recorded_read("config", infra_repo)), infra_repo),
    )
    process_fake.answer(
        ["ssh-keyscan"],
        lambda call: ProcessAnswer(
            stdout=f"{call.argv[-1]} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKey\n"
        ),
    )
    cluster = FakeCluster.of(*(FakeNode(f"node-{n}") for n in range(1, 5)))
    cluster.install(process_fake)
    config(
        infra={
            "repos": [
                {
                    "repo": REPO,
                    "path": str(infra_repo),
                    "kube_context": KUBE_CONTEXT,
                    "agent_access": "full",
                }
            ]
        },
        ssh={"key_dir": str(ssh_key_dir)},
    )


def test_plan_and_apply_write_known_hosts_before_ansible_runs(
    cli: Callable[..., Any],
    ansible_installed: Path,
    process_fake: ProcessFake,
    infra_commands: None,
) -> None:
    """`devops infra plan` and `devops infra apply` both write `known_hosts` before starting
    Ansible (`ansible-runner`)."""
    known_hosts = Path.home() / ".ssh" / "known_hosts"
    seen_before_plan: list[bool] = []
    answer_runner(process_fake, ansible_installed, "agent")
    original_handler = process_fake._answers[-1]

    def record_plan_run(call: ProcessCall) -> ProcessAnswer:
        seen_before_plan.append(known_hosts.is_file())
        return original_handler[1](call)

    process_fake._answers[-1] = (original_handler[0], record_plan_run)

    known_hosts.unlink(missing_ok=True)
    plan_res = cli("infra", "plan", REPO, PLAYBOOK, "--limit", "node-3.example.com", "-f", "json")
    assert plan_res.exit_code == 0, plan_res.output
    assert seen_before_plan == [True]
    plan = json.loads(plan_res.output)

    seen_before_apply: list[bool] = []
    answer_runs(
        process_fake,
        ansible_installed,
        after=lambda _call: seen_before_apply.append(known_hosts.is_file()),
    )
    # Remove known_hosts between plan and apply to prove apply writes it before Ansible runs.
    known_hosts.unlink(missing_ok=True)
    apply_res = cli(
        "infra",
        "apply",
        REPO,
        PLAYBOOK,
        "--plan",
        plan["id"],
        "--limit",
        "node-3.example.com",
        "--auto-approve",
    )
    assert apply_res.exit_code == 0, apply_res.output
    assert seen_before_apply
    assert all(seen_before_apply)


def test_plan_and_apply_go_on_without_the_key_of_a_host_outside_the_limit(
    cli: Callable[..., Any],
    ansible_installed: Path,
    process_fake: ProcessFake,
    infra_commands: None,
) -> None:
    """`node-1` (192.0.2.1) gives no key. A run on `node-3` alone goes on, and a run that needs `node-1` stops
    with its name (#11572)."""
    limit = ("--limit", "node-3.example.com")
    process_fake.answer(
        ["ssh-keyscan"],
        lambda call: (
            ProcessAnswer(returncode=1)
            if call.argv[-1] == "192.0.2.1"
            else ProcessAnswer(stdout=f"{call.argv[-1]} ssh-ed25519 AAAAC3Key\n")
        ),
    )
    answer_runs(process_fake, ansible_installed)

    refused = cli("infra", "plan", REPO, PLAYBOOK, "-f", "json")
    process_fake.answer(
        [str(ansible_installed / "ansible-playbook")],
        ProcessAnswer(stdout="  play #1:\n    hosts (1):\n      node-3.example.com\n"),
    )
    planned = cli("infra", "plan", REPO, PLAYBOOK, *limit, "-f", "json")
    plan_id = json.loads(planned.stdout)["id"]
    applied = cli("infra", "apply", REPO, PLAYBOOK, "--plan", plan_id, *limit, "--auto-approve")

    assert (refused.exit_code, planned.exit_code, applied.exit_code) == (1, 0, 0), applied.output
    assert "ssh-keyscan for host node-1.example.com" in " ".join(refused.output.split())


def test_a_host_of_the_limit_that_gives_no_key_stops_the_plan_and_the_apply(
    cli: Callable[..., Any],
    ansible_installed: Path,
    process_fake: ProcessFake,
    infra_commands: None,
) -> None:
    """`node-3` (192.0.2.3) is the one host of the limit. It gives a key for the first plan, and none
    for the apply of that plan and for the next plan (#11572)."""
    limit = ("--limit", "node-3.example.com")
    process_fake.answer(
        [str(ansible_installed / "ansible-playbook")],
        ProcessAnswer(stdout="  play #1:\n    hosts (1):\n      node-3.example.com\n"),
    )
    answer_runs(process_fake, ansible_installed)
    planned = cli("infra", "plan", REPO, PLAYBOOK, *limit, "-f", "json")
    plan_id = json.loads(planned.stdout)["id"]
    process_fake.answer(
        ["ssh-keyscan"],
        lambda call: (
            ProcessAnswer(returncode=1)
            if call.argv[-1] == "192.0.2.3"
            else ProcessAnswer(stdout=f"{call.argv[-1]} ssh-ed25519 AAAAC3Key\n")
        ),
    )

    applied = cli("infra", "apply", REPO, PLAYBOOK, "--plan", plan_id, *limit, "--auto-approve")
    refused = cli("infra", "plan", REPO, PLAYBOOK, *limit, "-f", "json")

    assert (planned.exit_code, applied.exit_code, refused.exit_code) == (0, 1, 1), applied.output
    for stopped in (applied, refused):
        assert "ssh-keyscan for host node-3.example.com" in " ".join(stopped.output.split())


def test_infra_drift_workflow_mounts_writable_ssh_dir_and_subpath_key() -> None:
    """WorkflowTemplate `infra-drift` mounts a writable `emptyDir` `ssh-dir` at `/home/devops/.ssh`
    and Secret `infra-ssh-key` key `id_ed25519` as a `subPath` at `/home/devops/.ssh/id_ed25519`."""
    doc = yaml.safe_load(INFRA_DRIFT_PATH.read_text(encoding="utf-8"))
    template = doc["spec"]["templates"][0]
    volumes = {v["name"]: v for v in template["volumes"]}
    mounts = {m["name"]: m for m in template["container"]["volumeMounts"]}
    env = {e["name"]: e.get("value") for e in template["container"]["env"]}

    assert volumes["ssh-dir"] == {"name": "ssh-dir", "emptyDir": {}}
    assert mounts["ssh-dir"] == {"name": "ssh-dir", "mountPath": "/home/devops/.ssh"}
    assert mounts["ssh-key"] == {
        "name": "ssh-key",
        "mountPath": "/home/devops/.ssh/id_ed25519",
        "subPath": "id_ed25519",
        "readOnly": True,
    }
    assert env["ANSIBLE_SSH_PRIVATE_KEY_FILE"] == "/home/devops/.ssh/id_ed25519"


def _evaluate_policy_rules(job: dict[str, Any]) -> list[str]:
    """Evaluate the volumes and volumeMounts CEL rules of `roadmap-service-jobs` on `job`."""
    docs = [doc for doc in yaml.safe_load_all(POLICY_PATH.read_text(encoding="utf-8")) if doc]
    policy = next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")
    environment = celpy.Environment()

    pod_spec = job["spec"]["template"]["spec"]
    labels = job["spec"]["template"]["metadata"]["labels"]
    variables = {
        "stage": False,
        "scan": False,
        "phases": True,
        "infraRow": labels.get("app.kubernetes.io/component")
        in {"roadmap-infra-plan", "roadmap-infra-apply"},
        "infraApply": labels.get("app.kubernetes.io/component") == "roadmap-infra-apply",
        "containers": [*pod_spec.get("initContainers", []), *pod_spec["containers"]],
    }
    activation = json_to_cel(
        {
            "request": {"operation": "CREATE"},
            "object": job,
            "oldObject": None,
            "variables": variables,
        }
    )
    failures: list[str] = []
    for validation in policy["spec"]["validations"]:
        expr = validation["expression"]
        if "ssh-dir" not in expr:
            continue
        program = environment.program(environment.compile(expr))
        if not bool(program.evaluate(activation)):
            failures.append(validation["message"])
    return failures


def _real_runner_job(row: ServiceRow) -> dict[str, Any]:
    cronjob = yaml.safe_load(CRONJOB_RUNNER_PATH.read_text(encoding="utf-8"))
    unit = RunnerUnit(
        row=row,
        repo=RepoRef(REPO),
        item=1,
        args=("roadmap", "step", str(row), "--repo", REPO),
        name=f"devops-cli-{row}-job-x",
        deadline=7200,
    )
    return runner_job(cronjob, unit)


@pytest.mark.parametrize(
    "row", [ServiceRow.INFRA_PLAN, ServiceRow.INFRA_APPLY], ids=["infra-plan", "infra-apply"]
)
def test_admission_policy_admits_ssh_dir_and_subpath_key_on_infra_rows(row: ServiceRow) -> None:
    """`roadmap-service-jobs` admits `ssh-dir` and `infra-ssh-key` `subPath` on `agent` of the
    infra rows."""
    job = _real_runner_job(row)
    assert _evaluate_policy_rules(job) == []


def test_admission_policy_refuses_ssh_dir_on_non_infra_row_or_other_container() -> None:
    """`roadmap-service-jobs` refuses `ssh-dir` on non-infra rows, on `prepare`/`publish`, and
    refuses any other `subPath`."""
    non_infra = _real_runner_job(ServiceRow.IMPLEMENT)
    non_infra["spec"]["template"]["spec"]["volumes"].append({"name": "ssh-dir", "emptyDir": {}})
    agent = next(
        c for c in non_infra["spec"]["template"]["spec"]["initContainers"] if c["name"] == "agent"
    )
    agent["volumeMounts"].append({"name": "ssh-dir", "mountPath": "/home/devops/.ssh"})
    assert len(_evaluate_policy_rules(non_infra)) == 2

    on_prepare = _real_runner_job(ServiceRow.INFRA_PLAN)
    prepare = next(
        c
        for c in on_prepare["spec"]["template"]["spec"]["initContainers"]
        if c["name"] == "prepare"
    )
    prepare["volumeMounts"].append({"name": "ssh-dir", "mountPath": "/home/devops/.ssh"})
    assert len(_evaluate_policy_rules(on_prepare)) == 1

    bad_subpath = copy.deepcopy(_real_runner_job(ServiceRow.INFRA_PLAN))
    bad_agent = next(
        c for c in bad_subpath["spec"]["template"]["spec"]["initContainers"] if c["name"] == "agent"
    )
    for mount in bad_agent["volumeMounts"]:
        if mount["name"] == "infra-ssh-key":
            mount["subPath"] = "other_key"
    assert len(_evaluate_policy_rules(bad_subpath)) == 1
