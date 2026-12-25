"""An Ansible infra repo in the shape of dan-petty/homelab, and the answers of its local reads (#5121).

`tests/fixtures/infra/homelab_shape/` holds the repo: the groups, host_vars and playbook names of
homelab, with `example.com` hosts and RFC 5737 addresses, and a `.devops/project.toml` that
declares its profile. `ansible_config.json` and
`ansible_inventory.json` beside it are the output of `ansible-config dump --format json
--only-changed` and `ansible-inventory -i ansible/inventory/hosts.yaml --list` in a copy of the repo, with the folder of the copy
as `{root}`. To record them again, copy the repo to a scratch folder, run the two commands there
with only `HOME`, `PATH` and `LANG` set, and put `{root}` in place of the folder.

`collections/example/infra/` is a collection whose role `nvidia` has an argument spec (#6678).
`answer_infra_reads` answers `ansible-galaxy collection install -r <file> -p <folder>` with a copy
of each collection of the file that `collections/<namespace>/<name>/` holds, into
`<folder>/ansible_collections/`, as an install puts it. `ansible_roles.json` is the output of
`ansible-doc -t role -l -j` in a copy of the repo after an install of `example.infra`. To record it
again, run `ansible-galaxy collection build` of the collection folder, install the built file with
`ansible-galaxy collection install -r <file> -p <scratch>/collections` (a requirements file that
names the built file with `type: file`), and run `ansible-doc -t role -l -j` in the copy of the
repo with only `HOME`, `PATH` and `LANG` set, `ANSIBLE_COLLECTIONS_PATH=<scratch>/collections` and
`ANSIBLE_COLLECTIONS_SCAN_SYS_PATH=False`. With no collection in the folder, the listing is `{}`,
because the roles of the repo have no argument spec.

The CI workflow of the complete repo is written into the copy, not kept under `tests/fixtures/`,
so no workflow check reads it as a workflow of this repository.

A command reads an infra repo at the head of its default branch at `origin`, exported into a
private folder (#5162). `answer_default_branch` answers the git commands of that read, and its
export writes the files of a folder, by default the checkout, as the tar file of `git archive`.
The Ansible reads run in the export, so their answers name the export where the recording names
`{root}`.

`runner_events/<run>.jsonl` holds the job events of a recorded check-mode run of
`ansible-runner` (#5124), one event on each line, in the order of their counter. The probe in
`runner_events/probe/` is a small infra repo with one host for each case: the k3s agent role of
dan-petty/homelab on node-3, the changes, skips and restart handler of a demo unit on node-1, a
reboot on node-2, a failed task on node-4 and the skips by a check-mode `when` on node-5. `agent`
is the run with `--limit node-3.example.com:!offline` (exit code 0, status `successful`), and
`site` is the run of `site.yaml` on all hosts (exit code 2, status `failed`). To record them again, copy the probe to `<scratch>/project`, make
the folder `<scratch>/state` with the files `node-token` and `demo.yaml` (`value: 41`), and run
`ansible-runner run <scratch> --playbook ansible/playbooks/site.yaml --ident <run> --limit <limit>
--quiet "--cmdline=--check --diff -v -i ansible/inventory/hosts.ini -e state_dir=<scratch>/state"`
with only `HOME`, `LANG` and the environment of `runner_env` set, and `probe/bin` first on PATH.
Then put `{project}` in place of `<scratch>/project`, `/srv/example` in place of `<scratch>/state`,
and `/root` in place of the home folder and its user.

`check_when` is the run of the play `ansible/playbooks/check_when.yaml` of the probe on node-5
(#5435, `--limit node-5.example.com`, exit code 0, status `successful`): record it as above with
`--playbook ansible/playbooks/check_when.yaml`.

`site_color` is the run `site` in a color terminal before #5352 (`--limit all:!offline`, exit code 2,
status `failed`): record it as above with `TERM=xterm-256color` and with no `ANSIBLE_NOCOLOR` in the
environment of `runner_env`. ansible-runner gives the run a pseudo-terminal, so the default
callback puts color codes around the text of each event. `terminal_events` answers a run with this
recording when the environment of the run is the environment of the recording.

An apply (#5125) runs the playbook on a few hosts at a time. `answer_runs` answers each run with
the recorded events of `site` of the hosts of its `--limit` only (`site_events`), with no failure,
and `FakeCluster` answers `kubectl` from a set of nodes: the reads, the drain check, the drain and
the uncordon. Both write each step in one list, so a test reads the order of the steps.

A node command (#5128) runs ad-hoc tasks. `FakeHosts` answers each ad-hoc `ansible-runner run` on
the nodes of a `FakeCluster`: the render of `devops_infra_node_service`, the restart of a unit and
the reboot, which gives the node a new kernel and a new boot ID. It writes each task to the list of
steps of the cluster, and with `reads` the cluster writes its node reads there too.
"""

from __future__ import annotations

import json
import shlex
import shutil
import tarfile
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import pytest
import yaml

from devops_cli.core.process import build_subprocess_env
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import FIXTURES

INFRA_FIXTURES: Final[Path] = FIXTURES / "infra"
RUNNER_EVENTS: Final[Path] = INFRA_FIXTURES / "runner_events"
# The exit code and the status file of each recorded run.
RECORDED_RUNS: Final[dict[str, tuple[int, str]]] = {
    "agent": (0, "successful"),
    "site": (2, "failed"),
    "site_color": (2, "failed"),
    "check_when": (0, "successful"),
}
# The `TERM` of the recorded run `site_color`: a color terminal.
COLOR_TERM: Final[str] = "xterm-256color"
_NOCOLOR: Final[str] = "ANSIBLE_NOCOLOR"
_PROJECT_MARK: Final[str] = "{project}"
INFRA_REPO_SHAPE: Final[Path] = INFRA_FIXTURES / "homelab_shape"
FIXTURE_COLLECTIONS: Final[Path] = INFRA_FIXTURES / "collections"
# The fixture collection whose role the recorded listing `ansible_roles.json` holds.
EXAMPLE_COLLECTION: Final[tuple[str, str]] = ("example", "infra")
ROLE_LIST_WORDS: Final[tuple[str, ...]] = ("-t", "role", "-l", "-j")
COLLECTIONS_PATH_ENV: Final[str] = "ANSIBLE_COLLECTIONS_PATH"
_COLLECTIONS_ROOT: Final[str] = "ansible_collections"
KUBE_CONTEXT: Final[str] = "homelab-example"
IN_SERVICE_HOSTS: Final[tuple[str, ...]] = tuple(f"192.0.2.{n}" for n in range(1, 5))
SSH_KEY_NAME: Final[str] = "ansible-id_ed25519-20261101"
DEFAULT_BRANCH: Final[str] = "origin/main"
ORIGIN_COMMIT: Final[str] = "f5961bd2da6856e31914037c0f048337989dfbe7"
OLD_COMMIT: Final[str] = "6b5a7fa70022cffbdc09ff0e5c6e82ac7916b864"
_OUTPUT: Final[str] = "--output="
_CONFIG_OPTION: Final[str] = "-c"
_GIT_DIR: Final[str] = ".git"
_CI_WORKFLOW: Final[str] = ".github/workflows/lint.yml"
_CI_TEXT: Final[str] = (
    "name: lint\non: [pull_request]\npermissions: {}\njobs:\n  lint:\n    runs-on: ubuntu-latest\n"
    "    steps:\n      - run: ansible-lint\n"
)


def ansible_command(command: str, *words: str) -> Callable[[ProcessCall], bool]:
    """A matcher of the Ansible command `command` in any folder, with `words` next."""
    return lambda call: (
        Path(call.argv[0]).name == command and call.argv[1 : 1 + len(words)] == words
    )


def recorded_read(name: str, root: Path) -> Any:
    """The recorded output `ansible_<name>.json`, with `root` in place of `{root}`."""
    text = (INFRA_FIXTURES / f"ansible_{name}.json").read_text(encoding="utf-8")
    return json.loads(text.replace("{root}", str(root)))


def recorded_events(run: str, project: Path) -> list[dict[str, Any]]:
    """The job events of the recorded run `run`, with `project` in place of `{project}`."""
    text = (RUNNER_EVENTS / f"{run}.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.replace(_PROJECT_MARK, str(project)).splitlines()]


def answer_runner(fake: ProcessFake, bin_dir: Path, run: str, *, status: str | None = None) -> None:
    """Answer `ansible-runner run <private data folder>` as the recorded run `run` ended: its job
    events in `artifacts/<ident>/job_events/<counter>-<uuid>.json` with the project folder of the
    call, its `status` and `rc` files, and its exit code. `status` gives another status file,
    such as `timeout`."""
    returncode, recorded = RECORDED_RUNS[run]

    def answer(call: ProcessCall) -> ProcessAnswer:
        private = Path(call.argv[2])
        ident = call.argv[call.argv.index("--ident") + 1]
        artifacts = private / "artifacts" / ident
        job_events = artifacts / "job_events"
        job_events.mkdir(parents=True)
        for event in recorded_events(run, private / "project"):
            name = f"{event['counter']}-{event['uuid']}.json"
            (job_events / name).write_text(json.dumps(event), encoding="utf-8")
        (artifacts / "status").write_text(status or recorded, encoding="utf-8")
        (artifacts / "rc").write_text(str(returncode), encoding="utf-8")
        return ProcessAnswer(returncode=returncode)

    fake.answer([str(bin_dir / "ansible-runner"), "run"], answer)


def answer_default_branch(
    fake: ProcessFake,
    checkout: Path,
    *,
    tree: Path | None = None,
    commit: str = ORIGIN_COMMIT,
    checkout_branch: str = "main",
    checkout_commit: str | None = None,
) -> None:
    """Answer the git commands that read the default branch of the checkout at `checkout`: the
    fetch, `origin/main` at `commit`, the checkout on `checkout_branch` at `checkout_commit`
    (default `commit`), and the export, which writes the files of `tree` (default the checkout,
    as they are at the time of the call) as a tar file."""
    fake.answer(git_command(checkout, "fetch", "--quiet", "origin"), ProcessAnswer())
    fake.answer(
        git_command(checkout, "rev-parse", "refs/remotes/origin/HEAD"),
        ProcessAnswer(stdout=f"{commit}\n{DEFAULT_BRANCH}\n"),
    )
    fake.answer(
        git_command(checkout, "rev-parse", "HEAD"),
        ProcessAnswer(stdout=f"{checkout_commit or commit}\n{checkout_branch}\n"),
    )
    fake.answer(git_command(checkout, "archive"), _export(tree or checkout))


def git_words(call: ProcessCall) -> tuple[str, ...]:
    """The words of a `git -C <folder>` call after the folder and each `-c <value>`."""
    words = call.argv[3:]
    while words[:1] == (_CONFIG_OPTION,):
        words = words[2:]
    return words


def git_command(checkout: Path, *words: str) -> Callable[[ProcessCall], bool]:
    """Whether a call is `git -C <checkout>` whose words after each `-c <value>` start with
    `words`."""

    def matches(call: ProcessCall) -> bool:
        return call.argv[:3] == ("git", "-C", str(checkout)) and (
            git_words(call)[: len(words)] == words
        )

    return matches


def _export(source: Path) -> Callable[[ProcessCall], ProcessAnswer]:
    """The answer of `git archive --output=<file>`: a tar file of the files of `source`, with no
    `.git` folder."""

    def answer(call: ProcessCall) -> ProcessAnswer:
        output = next(word[len(_OUTPUT) :] for word in call.argv if word.startswith(_OUTPUT))
        with tarfile.open(output, "w") as tar:
            for path in sorted(source.rglob("*")):
                relative = path.relative_to(source)
                if relative.parts[0] != _GIT_DIR:
                    tar.add(path, arcname=relative.as_posix(), recursive=False)
        return ProcessAnswer()

    return answer


def in_export(text: str, root: Path) -> Callable[[ProcessCall], ProcessAnswer]:
    """An answer that prints `text` with the folder of the call, the export, in place of
    `root`."""
    return lambda call: ProcessAnswer(stdout=text.replace(str(root), str(call.cwd)))


def answer_infra_reads(
    fake: ProcessFake,
    root: Path,
    *,
    config: Any = None,
    inventory: Any = None,
    contexts: Sequence[str] = (KUBE_CONTEXT,),
    known_hosts: Collection[str] = IN_SERVICE_HOSTS,
) -> None:
    """Answer the reads of an onboarding of the repo at `root`: the read of its default branch,
    whose export holds the files of the checkout, the config dump and the inventory in the export
    (recorded unless given, with each path of `root` in the export), the install of the pinned
    collections (`install_fixtures`) and their roles (`role_listing`), the kubeconfig contexts, and
    `ssh-keygen -F`, which finds each host of `known_hosts`."""
    answer_default_branch(fake, root)
    dump = recorded_read("config", root) if config is None else config
    listing = recorded_read("inventory", root) if inventory is None else inventory
    fake.answer(ansible_command("ansible-config", "dump"), in_export(json.dumps(dump), root))
    fake.answer(ansible_command("ansible-inventory"), in_export(json.dumps(listing), root))
    fake.answer(ansible_command("ansible-galaxy", "collection", "install"), install_fixtures)
    fake.answer(ansible_command("ansible-doc", *ROLE_LIST_WORDS), role_listing)
    fake.answer(
        ["kubectl", "config", "get-contexts"],
        ProcessAnswer(stdout="".join(f"{name}\n" for name in contexts)),
    )

    def keygen(call: ProcessCall) -> ProcessAnswer:
        host = call.argv[2]
        if host in known_hosts:
            return ProcessAnswer(stdout=f"# Host {host} found: line 1\n{host} ssh-ed25519 AAAA\n")
        return ProcessAnswer(returncode=1)

    fake.answer(["ssh-keygen", "-F"], keygen)


def answer_keyscan(fake: ProcessFake) -> None:
    """Answer each `ssh-keyscan` call with one ed25519 host key for the requested host (#9624)."""

    def keyscan(call: ProcessCall) -> ProcessAnswer:
        host = call.argv[-1]
        if "-p" in call.argv:
            port = call.argv[call.argv.index("-p") + 1]
            token = f"[{host}]:{port}"
        else:
            token = host
        return ProcessAnswer(stdout=f"{token} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey\n")

    fake.answer(["ssh-keyscan"], keyscan)


def _word_after(call: ProcessCall, option: str) -> str:
    return call.argv[call.argv.index(option) + 1]


def install_fixtures(call: ProcessCall) -> ProcessAnswer:
    """The answer of `ansible-galaxy collection install -r <file> -p <folder>`: a copy of each
    collection that the file names and that `collections/<namespace>/<name>/` of the infra
    fixtures holds, into `<folder>/ansible_collections/<namespace>/<name>`. A collection with no
    fixture is not copied: the pinned collections of the homelab shape hold no role."""
    requirements = yaml.safe_load(Path(_word_after(call, "-r")).read_text(encoding="utf-8"))
    target = Path(_word_after(call, "-p")) / _COLLECTIONS_ROOT
    for entry in requirements["collections"]:
        namespace, name = entry["name"].split(".", 1)
        source = FIXTURE_COLLECTIONS / namespace / name
        if source.is_dir():
            shutil.copytree(source, target / namespace / name)
    return ProcessAnswer()


def role_listing(call: ProcessCall) -> ProcessAnswer:
    """The answer of `ansible-doc -t role -l -j`: the recorded listing `ansible_roles.json` when the
    `ANSIBLE_COLLECTIONS_PATH` of the call holds the fixture collection `example.infra`, else `{}`,
    the listing of the homelab shape, whose roles have no argument spec."""
    folder = (call.env or {}).get(COLLECTIONS_PATH_ENV)
    held = folder is not None and Path(folder, _COLLECTIONS_ROOT, *EXAMPLE_COLLECTION).is_dir()
    listing = recorded_read("roles", INFRA_REPO_SHAPE) if held else {}
    return ProcessAnswer(stdout=json.dumps(listing))


@pytest.fixture
def infra_repo(tmp_path: Path) -> Path:
    """A copy of the homelab-shaped repo at `<tmp_path>/repo`, with a CI workflow."""
    repo = tmp_path / "repo"
    shutil.copytree(INFRA_REPO_SHAPE, repo)
    workflow = repo / _CI_WORKFLOW
    workflow.parent.mkdir(parents=True)
    workflow.write_text(_CI_TEXT, encoding="utf-8")
    return repo


@pytest.fixture
def ansible_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> Path:
    """The `bin` folder of an Ansible tool environment whose `ansible-runner` is on PATH, as the
    devtools image has it (#4362). `process_fake` answers the commands and finds each other tool."""
    bin_dir = tmp_path / "ansible" / "bin"
    bin_dir.mkdir(parents=True)
    runner = bin_dir / "ansible-runner"
    runner.write_text("#!/bin/sh\n", encoding="utf-8")
    lookup = shutil.which

    def which(cmd: str, *args: Any, **kwargs: Any) -> str | None:
        return str(runner) if cmd == runner.name else lookup(cmd, *args, **kwargs)

    monkeypatch.setattr(shutil, "which", which)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    return bin_dir.resolve()


@pytest.fixture
def ssh_key_dir(tmp_path: Path) -> Path:
    """A `devops ssh` key folder with one key of the prefix `ansible`."""
    key_dir = tmp_path / "ssh"
    key_dir.mkdir()
    (key_dir / SSH_KEY_NAME).write_text("private\n", encoding="utf-8")
    (key_dir / f"{SSH_KEY_NAME}.pub").write_text("ssh-ed25519 AAAA ansible\n", encoding="utf-8")
    return key_dir


def site_events(project: Path, hosts: Collection[str], run: str = "site") -> list[dict[str, Any]]:
    """The job events of the recorded run `run` of all hosts (`site` or `site_color`) of `hosts`
    only, without the failed task of node-4, so the run ends successful."""
    events = []
    for event in recorded_events(run, project):
        host = (event.get("event_data") or {}).get("host")
        if event["event"] != "runner_on_failed" and (host is None or host in hosts):
            events.append(event)
    return events


def terminal_events(call: ProcessCall, project: Path) -> list[dict[str, Any]]:
    """The job events of the hosts of the limit of `call` as the terminal of the run gives them:
    the recorded run `site_color` when the environment of the run is the environment of that
    recording (the `TERM` of a color terminal and no `ANSIBLE_NOCOLOR`), else the run `site`. The
    environment is the one that the process runner gives the child, with the `TERM` of the
    person."""
    env = build_subprocess_env(
        call.env, isolate_env=call.isolate_env, extra_allowed_keys=call.extra_allowed_env
    )
    color = env.get("TERM") == COLOR_TERM and _NOCOLOR not in env
    return site_events(project, limit_hosts(call), "site_color" if color else "site")


def limit_hosts(call: ProcessCall) -> tuple[str, ...]:
    """The hosts of the `--limit` of an `ansible-runner run`: each term, without the offline
    exclusion that follows a colon and without each `!` term of a comma limit."""
    pattern = call.argv[call.argv.index("--limit") + 1]
    terms = (term.split(":", 1)[0] for term in pattern.split(","))
    return tuple(term for term in terms if not term.startswith("!"))


def is_check_run(call: ProcessCall) -> bool:
    """Whether an `ansible-runner run` runs in check mode."""
    prefix = "--cmdline="
    words = next(word[len(prefix) :] for word in call.argv if word.startswith(prefix))
    return "--check" in shlex.split(words)


EventsOf = Callable[[ProcessCall, Path], list[dict[str, Any]]]


def _site_of_limit(call: ProcessCall, project: Path) -> list[dict[str, Any]]:
    return site_events(project, limit_hosts(call))


def answer_runs(
    fake: ProcessFake,
    bin_dir: Path,
    *,
    events: EventsOf = _site_of_limit,
    steps: list[str] | None = None,
    after: Callable[[ProcessCall], None] | None = None,
) -> None:
    """Answer each `ansible-runner run` with the events that `events` gives for the call and
    the project folder of the call: by default the recorded events of `site` of the hosts of its
    limit. The run ends `failed` with exit code 2 when an event is a failure, else `successful`.
    Each call adds `check <hosts>` or `run <hosts>` to `steps`, then `after` runs."""

    def answer(call: ProcessCall) -> ProcessAnswer:
        private = Path(call.argv[2])
        ident = call.argv[call.argv.index("--ident") + 1]
        artifacts = private / "artifacts" / ident
        job_events = artifacts / "job_events"
        job_events.mkdir(parents=True)
        written = events(call, private / "project")
        for event in written:
            (job_events / f"{event['counter']}-{event['uuid']}.json").write_text(
                json.dumps(event), encoding="utf-8"
            )
        failed = any(event["event"] == "runner_on_failed" for event in written)
        returncode = 2 if failed else 0
        (artifacts / "status").write_text("failed" if failed else "successful", encoding="utf-8")
        (artifacts / "rc").write_text(str(returncode), encoding="utf-8")
        if steps is not None:
            kind = "check" if is_check_run(call) else "run"
            steps.append(f"{kind} {','.join(limit_hosts(call))}")
        if after is not None:
            after(call)
        return ProcessAnswer(returncode=returncode)

    fake.answer([str(bin_dir / "ansible-runner"), "run"], answer)


_GIB_KI: Final[int] = 1024 * 1024
_API_DOWN: Final[str] = (
    "The connection to the server 192.0.2.1:6443 was refused - did you specify the right host or "
    "port?\n"
)


@dataclass
class FakeNode:
    """One Kubernetes node of `FakeCluster`."""

    name: str
    ready: str = "True"
    cordoned: bool = False
    gpus: int | None = 1
    capacity_gib: int = 16
    allocatable_gib: int = 15
    pressure: tuple[str, ...] = ()
    kernel: str = "6.12.0"
    boot_id: str = "boot-1"
    labels: dict[str, str] = field(default_factory=dict)

    def item(self) -> dict[str, Any]:
        """The node as `kubectl get node -o json` prints it."""
        conditions = [{"type": "Ready", "status": self.ready}]
        conditions += [
            {"type": kind, "status": "True" if kind in self.pressure else "False"}
            for kind in ("MemoryPressure", "DiskPressure", "PIDPressure")
        ]
        allocatable = {"memory": f"{self.allocatable_gib * _GIB_KI}Ki"}
        if self.gpus is not None:
            allocatable["nvidia.com/gpu"] = str(self.gpus)
        return {
            "metadata": {"name": self.name, "labels": dict(self.labels)},
            "spec": {"unschedulable": True} if self.cordoned else {},
            "status": {
                "conditions": conditions,
                "capacity": {"memory": f"{self.capacity_gib * _GIB_KI}Ki"},
                "allocatable": allocatable,
                "nodeInfo": {
                    "kernelVersion": self.kernel,
                    "kubeletVersion": "v1.37.2+k3s1",
                    "bootID": self.boot_id,
                },
            },
        }


def _pod(node: str, grace: int) -> dict[str, Any]:
    """A running pod of a ReplicaSet on `node` with the grace period `grace`."""
    return {
        "metadata": {"name": f"app-{node}", "ownerReferences": [{"kind": "ReplicaSet"}]},
        "spec": {"nodeName": node, "terminationGracePeriodSeconds": grace},
        "status": {"phase": "Running"},
    }


def _pinned_pod(node: str, app: str) -> dict[str, Any]:
    """A pod of the Deployment `app` on `node` that mounts the claim `data-<app>`."""
    return {
        "metadata": {
            "namespace": "apps",
            "name": f"{app}-5d9c8b7f6c-abcde",
            "labels": {"pod-template-hash": "5d9c8b7f6c"},
            "ownerReferences": [{"kind": "ReplicaSet", "name": f"{app}-5d9c8b7f6c"}],
        },
        "spec": {
            "nodeName": node,
            "volumes": [{"name": "data", "persistentVolumeClaim": {"claimName": f"data-{app}"}}],
        },
        "status": {"phase": "Running"},
    }


def selector_pod(app: str, node_selector: dict[str, str]) -> dict[str, Any]:
    """A running pod of the Deployment `app` in `apps` that only a node with the labels
    `node_selector` can run, and that mounts no volume."""
    return {
        "metadata": {
            "namespace": "apps",
            "name": f"{app}-5d9c8b7f6c-abcde",
            "labels": {"pod-template-hash": "5d9c8b7f6c"},
            "ownerReferences": [{"kind": "ReplicaSet", "name": f"{app}-5d9c8b7f6c"}],
        },
        "spec": {"nodeSelector": dict(node_selector)},
        "status": {"phase": "Running"},
    }


def _local_volume(node: str, app: str) -> dict[str, Any]:
    """The local PersistentVolume `pv-<app>`, which only `node` can mount."""
    term = {
        "matchExpressions": [{"key": "kubernetes.io/hostname", "operator": "In", "values": [node]}]
    }
    return {
        "metadata": {"name": f"pv-{app}"},
        "spec": {"nodeAffinity": {"required": {"nodeSelectorTerms": [term]}}},
    }


@dataclass
class FakeCNPGCluster:
    """One CloudNativePG cluster of `FakeCluster`."""

    name: str
    namespace: str
    node: str
    instances: int = 1
    phase: str = "Cluster in healthy state"
    primary_ready: bool = True
    in_progress: bool = False
    reuse_pvc: bool = True
    tracking_id: str | None = None

    def item(self) -> dict[str, Any]:
        """The Cluster as `kubectl get clusters.postgresql.cnpg.io -o json` prints it."""
        annotations: dict[str, str] = {}
        if self.tracking_id:
            annotations["argocd.argoproj.io/tracking-id"] = self.tracking_id
        return {
            "apiVersion": "postgresql.cnpg.io/v1",
            "kind": "Cluster",
            "metadata": {
                "name": self.name,
                "namespace": self.namespace,
                "annotations": annotations,
            },
            "spec": {
                "instances": self.instances,
                "nodeMaintenanceWindow": {
                    "inProgress": self.in_progress,
                    "reusePVC": self.reuse_pvc,
                },
            },
            "status": {
                "instances": self.instances,
                "currentPrimary": f"{self.name}-1",
                "targetPrimary": f"{self.name}-1",
                "phase": self.phase,
                "readyInstances": self.instances if self.primary_ready else 0,
            },
        }

    def primary_pod_item(self) -> dict[str, Any]:
        """The primary pod of the cluster as `kubectl get pod -o json` prints it."""
        return {
            "metadata": {
                "name": f"{self.name}-1",
                "namespace": self.namespace,
                "labels": {
                    "cnpg.io/cluster": self.name,
                    "cnpg.io/instanceRole": "primary",
                },
            },
            "spec": {
                "nodeName": self.node,
                "terminationGracePeriodSeconds": 30,
            },
            "status": {
                "phase": "Running",
                "conditions": [
                    {"type": "Ready", "status": "True" if self.primary_ready else "False"}
                ],
            },
        }


@dataclass
class FakeCluster:
    """`kubectl` of the kube context `KUBE_CONTEXT`, answered from `nodes`. A cordon or a drain
    cordons the node, an uncordon makes it schedulable, a drain check of a node in `blocked` fails
    as a PodDisruptionBudget makes it fail, and while `down` is above zero each call fails as
    during a restart of the API server, and counts it down. Each change and drain check is added to
    `steps`. `failing_node_reads` holds the number of reads of a node that fail, and `pod_nodes`
    the node of a named pod."""

    nodes: dict[str, FakeNode]
    steps: list[str] = field(default_factory=list)
    blocked: set[str] = field(default_factory=set)
    drain_check_stderr: dict[str, str] = field(default_factory=dict)
    down: int = 0
    # The grace period in seconds of a pod of a ReplicaSet on each node; a node with none has no
    # pod that a drain evicts.
    graces: dict[str, int] = field(default_factory=dict)
    # The Deployment on each node whose pod mounts a volume that only that node can mount.
    pinned: dict[str, str] = field(default_factory=dict)
    # Other pods of each node, as `kubectl get pods -o json` prints them.
    extra_pods: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    # The RuntimeClass objects of the cluster, by name.
    runtimeclasses: dict[str, dict[str, Any]] = field(default_factory=dict)
    # The resource kinds of a `kubectl get` read that fail; each read of a kind in the set fails.
    failing: set[str] = field(default_factory=set)
    # The number of reads of each node that fail; each read counts down.
    failing_node_reads: dict[str, int] = field(default_factory=dict)
    # The node of each named pod, as `kubectl get pod <name> -o json` prints it.
    pod_nodes: dict[str, str] = field(default_factory=dict)
    # The CloudNativePG clusters in the Kubernetes cluster.
    cnpg_clusters: dict[str, FakeCNPGCluster] = field(default_factory=dict)
    # The Argo CD Application objects in the cluster.
    applications: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Patch errors to simulate
    patch_error: str | None = None
    patch_close_error: str | None = None
    # Whether each read of the nodes (`get nodes`) and of one node (`get node <name>`) is a step.
    reads: bool = False
    # Runs on each read of one node, before the answer, such as a node that boots after a read.
    on_node_read: Callable[[FakeNode], None] | None = None

    @classmethod
    def of(cls, *nodes: FakeNode) -> FakeCluster:
        return cls(nodes={node.name: node for node in nodes})

    def install(self, fake: ProcessFake, context: str = KUBE_CONTEXT) -> None:
        fake.answer(["kubectl", "--context", context], self._answer)

    def _answer(self, call: ProcessCall) -> ProcessAnswer:
        if self.down > 0:
            self.down -= 1
            return ProcessAnswer(returncode=1, stderr=_API_DOWN)
        args = call.argv[4:]
        if args[0] == "get":
            return self._read(args)
        return self._change(args)

    def _read_pods(self, args: tuple[str, ...]) -> ProcessAnswer:
        name = args[args.index("--field-selector") + 1].removeprefix("spec.nodeName=")
        pods = [_pod(name, self.graces[name])] if name in self.graces else []
        if name in self.pinned:
            pods.append(_pinned_pod(name, self.pinned[name]))
        pods += list(self.extra_pods.get(name) or ())
        for c in self.cnpg_clusters.values():
            if c.node == name:
                pods.append(c.primary_pod_item())
        return ProcessAnswer(stdout=json.dumps({"items": pods}))

    def _read_cnpg(self, args: tuple[str, ...]) -> ProcessAnswer:
        if "-A" in args or "--all-namespaces" in args:
            items = [c.item() for c in self.cnpg_clusters.values()]
            return ProcessAnswer(stdout=json.dumps({"items": items}))
        name = args[2]
        found_cnpg = next((c for c in self.cnpg_clusters.values() if c.name == name), None)
        if found_cnpg is None:
            return ProcessAnswer(
                returncode=1, stderr=f'clusters.postgresql.cnpg.io "{name}" not found\n'
            )
        return ProcessAnswer(stdout=json.dumps(found_cnpg.item()))

    def _read_app(self, args: tuple[str, ...]) -> ProcessAnswer:
        name = args[2]
        app = self.applications.get(name)
        if app is None:
            return ProcessAnswer(
                returncode=1, stderr=f'applications.argoproj.io "{name}" not found\n'
            )
        return ProcessAnswer(stdout=json.dumps(app))

    def _read_pod_single(self, args: tuple[str, ...]) -> ProcessAnswer:
        name = args[2]
        if name in self.pod_nodes:
            item = {"metadata": {"name": name}, "spec": {"nodeName": self.pod_nodes[name]}}
            return ProcessAnswer(stdout=json.dumps(item))
        found_pod_c = next((c for c in self.cnpg_clusters.values() if f"{c.name}-1" == name), None)
        if found_pod_c is not None:
            return ProcessAnswer(stdout=json.dumps(found_pod_c.primary_pod_item()))
        return ProcessAnswer(returncode=1, stderr=f'pods "{name}" not found\n')

    def _read_node_single(self, name: str) -> ProcessAnswer:
        if self.failing_node_reads.get(name, 0) > 0:
            self.failing_node_reads[name] -= 1
            return ProcessAnswer(returncode=1, stderr=f'error: the read of node "{name}" failed\n')
        found = self.nodes.get(name)
        if found is None:
            return ProcessAnswer(returncode=1, stderr=f'nodes "{name}" not found\n')
        if self.on_node_read is not None:
            self.on_node_read(found)
        return ProcessAnswer(stdout=json.dumps(found.item()))

    def _read(self, args: tuple[str, ...]) -> ProcessAnswer:
        kind = args[1]
        if self.reads and kind in ("nodes", "node"):
            self.steps.append(" ".join(args[:3]) if kind == "node" else "get nodes")
        if kind in self.failing:
            return ProcessAnswer(returncode=1, stderr=f'error: the read of "{kind}" failed\n')
        return self._read_kind(kind, args)

    def _read_kind(self, kind: str, args: tuple[str, ...]) -> ProcessAnswer:
        """The answer of a `kubectl get` read of `kind`."""
        if kind == "nodes":
            return ProcessAnswer(
                stdout=json.dumps({"items": [node.item() for node in self.nodes.values()]})
            )
        if kind == "runtimeclasses.node.k8s.io":
            return ProcessAnswer(stdout=json.dumps({"items": list(self.runtimeclasses.values())}))
        if kind == "pods":
            return self._read_pods(args)
        if kind == "pvc":
            claims = [
                {
                    "metadata": {"namespace": "apps", "name": f"data-{app}"},
                    "spec": {"volumeName": f"pv-{app}"},
                }
                for app in self.pinned.values()
            ]
            return ProcessAnswer(stdout=json.dumps({"items": claims}))
        if kind == "pv":
            volumes = [_local_volume(node, app) for node, app in self.pinned.items()]
            return ProcessAnswer(stdout=json.dumps({"items": volumes}))
        if kind in ("clusters.postgresql.cnpg.io", "cluster.postgresql.cnpg.io", "clusters"):
            return self._read_cnpg(args)
        if kind in ("application", "applications", "applications.argoproj.io"):
            return self._read_app(args)
        if kind == "pod":
            return self._read_pod_single(args)
        return self._read_node_single(args[2])

    def _patch(self, args: tuple[str, ...]) -> ProcessAnswer:
        patch_data = json.loads(args[args.index("-p") + 1])
        maint = (patch_data.get("spec") or {}).get("nodeMaintenanceWindow") or {}
        in_prog = maint.get("inProgress", False)
        if in_prog and self.patch_error is not None:
            return ProcessAnswer(returncode=1, stderr=self.patch_error)
        if not in_prog and self.patch_close_error is not None:
            return ProcessAnswer(returncode=1, stderr=self.patch_close_error)
        target = args[2]
        found_patch = next((c for c in self.cnpg_clusters.values() if c.name == target), None)
        if found_patch is None:
            return ProcessAnswer(
                returncode=1, stderr=f'clusters.postgresql.cnpg.io "{target}" not found\n'
            )
        found_patch.in_progress = maint.get("inProgress", found_patch.in_progress)
        found_patch.reuse_pvc = maint.get("reusePVC", found_patch.reuse_pvc)
        action = "open" if found_patch.in_progress else "close"
        self.steps.append(f"patch {target} {action}")
        return ProcessAnswer(stdout=f"cluster.postgresql.cnpg.io/{target} patched\n")

    def _change(self, args: tuple[str, ...]) -> ProcessAnswer:
        if args[0] == "patch":
            return self._patch(args)
        node = self.nodes[args[1]]
        if args[0] == "cordon":
            self.steps.append(f"cordon {node.name}")
            node.cordoned = True
            return ProcessAnswer(stdout=f"node/{node.name} cordoned\n")
        if args[0] == "drain" and "--dry-run=server" in args:
            self.steps.append(f"drain check {node.name}")
            if node.name in self.drain_check_stderr:
                return ProcessAnswer(returncode=1, stderr=self.drain_check_stderr[node.name])
            if node.name in self.blocked:
                return ProcessAnswer(
                    returncode=1,
                    stderr='error when evicting pods/"db-1" -n "db": global timeout reached: 30s\n',
                )
            for c in self.cnpg_clusters.values():
                if c.node == node.name and c.instances == 1 and not c.in_progress:
                    return ProcessAnswer(
                        returncode=1,
                        stderr=(
                            f'error when evicting pods/"{c.name}-1" -n "{c.namespace}": '
                            "global timeout reached: 30s\n"
                        ),
                    )
            return ProcessAnswer(stdout=f"node/{node.name} drained (server dry run)\n")
        if args[0] == "drain":
            self.steps.append(f"drain {node.name}")
            node.cordoned = True
            return ProcessAnswer(stdout=f"node/{node.name} drained\n")
        if args[0] == "uncordon":
            self.steps.append(f"uncordon {node.name}")
            node.cordoned = False
            return ProcessAnswer(stdout=f"node/{node.name} uncordoned\n")
        raise AssertionError(args)


_DEBUG: Final[str] = "ansible.builtin.debug"
_SYSTEMD: Final[str] = "ansible.builtin.systemd_service"
_REBOOT: Final[str] = "ansible.builtin.reboot"


def ad_hoc_option(call: ProcessCall, name: str) -> str:
    """The value of the option `name` of an ad-hoc `ansible-runner run`."""
    return call.argv[call.argv.index(name) + 1]


def ad_hoc_words(call: ProcessCall) -> list[str]:
    """The words of `--cmdline=` of an ad-hoc `ansible-runner run`, which go to `ansible`."""
    prefix = "--cmdline="
    return shlex.split(next(word[len(prefix) :] for word in call.argv if word.startswith(prefix)))


def is_ad_hoc(call: ProcessCall) -> bool:
    """Whether a call is an ad-hoc `ansible-runner run`: one with an artifact folder of its own."""
    return Path(call.argv[0]).name == "ansible-runner" and "--artifact-dir" in call.argv


@dataclass
class FakeHosts:
    """The hosts of the nodes of `cluster`, as ad-hoc `ansible-runner run` tasks reach them. The
    node of a host is its first DNS label. The render of `devops_infra_node_service` gives the
    value of `units`, else `k3s-agent`. A restart of a unit or a reboot fails on a host of
    `failed` with its message. A reboot gives the node `kernel_after` and a new boot ID. A node in
    `not_ready` is not Ready after its restart or reboot. Each task is a step of the cluster:
    `render <host>`, `restart <host> <unit>` or `reboot <host>`."""

    cluster: FakeCluster
    units: dict[str, str] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    not_ready: set[str] = field(default_factory=set)
    kernel_after: str = "6.12.1"

    def install(self, fake: ProcessFake) -> None:
        fake.answer(is_ad_hoc, self._answer)

    def _answer(self, call: ProcessCall) -> ProcessAnswer:
        folder = Path(ad_hoc_option(call, "--artifact-dir")) / ad_hoc_option(call, "--ident")
        job_events = folder / "job_events"
        job_events.mkdir(parents=True)
        module, args = ad_hoc_option(call, "-m"), ad_hoc_option(call, "-a")
        failed = False
        for number, host in enumerate(ad_hoc_option(call, "--hosts").split(","), start=1):
            event, res = self._task(host, module, args)
            failed = failed or event != "runner_on_ok"
            body = {"event": event, "counter": number, "event_data": {"host": host, "res": res}}
            (job_events / f"{number}-{host}.json").write_text(json.dumps(body), encoding="utf-8")
        return ProcessAnswer(returncode=2 if failed else 0)

    def _task(self, host: str, module: str, args: str) -> tuple[str, dict[str, Any]]:
        steps = self.cluster.steps
        if module == _DEBUG:
            steps.append(f"render {host}")
            return "runner_on_ok", {"msg": self.units.get(host, "k3s-agent"), "changed": False}
        node = self.cluster.nodes[host.split(".", 1)[0]]
        if module == _SYSTEMD:
            unit = dict(word.split("=", 1) for word in args.split())["name"]
            steps.append(f"restart {host} {unit}")
        elif module == _REBOOT:
            steps.append(f"reboot {host}")
        else:
            raise AssertionError(module)
        if host in self.failed:
            return "runner_on_failed", {"msg": self.failed[host], "changed": False}
        if module == _REBOOT:
            node.kernel = self.kernel_after
            node.boot_id = f"{node.boot_id}-next"
        if node.name in self.not_ready:
            node.ready = "False"
        return "runner_on_ok", {"changed": True}
