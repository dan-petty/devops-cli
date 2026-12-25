# infra-apply Specification

## Purpose
How `devops infra apply` runs a saved plan of an infra repo on its hosts: the level that an agent needs, the guards of the plan, the commit, the host keys and the health of the cluster, one disruptive node at a time, the stops, the audit record and the dry run.

## Requirements

### Requirement: The level that an apply needs
An agent caller SHALL be refused with the error code `INFRA_ACCESS_REFUSED`, before any process starts, when the agent access level of the repo is below `safe`, or below `full` for a plan with a disruptive class or an unchecked task. A person SHALL apply at every level.

#### Scenario: An agent at plan
- **WHEN** an agent applies a plan on a repo at the level `plan`
- **THEN** the command exits 1, says that the apply needs `safe` and names `infra.repos[].agent_access`, and starts no process

#### Scenario: An agent at safe and a disruptive plan
- **WHEN** an agent applies a plan with `service-restart:k3s-agent` on a repo at the level `safe`
- **THEN** the command exits 1 and says that the apply needs `full`

#### Scenario: An agent at safe and a plan with no disruptive class
- **WHEN** an agent applies a plan with one changed task, no disruptive class and no unchecked task on a repo at the level `safe`
- **THEN** the apply ends `ok`

#### Scenario: A person at none
- **WHEN** a person applies a disruptive plan on a repo at the level `none`
- **THEN** the apply ends `ok`

### Requirement: The apply runs only the saved plan as it was
The command SHALL refuse a plan id that is not 64 lower-case hexadecimal characters, a plan that the repo does not have, a record whose facts do not give its id, a plan that failed, a plan older than `infra.plan_max_age_hours`, and a playbook, limit or tags other than the plan's, before any process starts.

#### Scenario: A changed record
- **WHEN** the record of the plan changed after the plan
- **THEN** the command exits 1, says that the record changed after the plan, and changes no node

#### Scenario: An old plan
- **WHEN** the plan ran 25 hours ago and `infra.plan_max_age_hours` is 24
- **THEN** the command exits 1 and names `infra.plan_max_age_hours`

#### Scenario: Another limit
- **WHEN** the plan has the limit `node-3.example.com` and the caller gives `node-4.example.com`
- **THEN** the command exits 1 and names both limits

#### Scenario: An id that is a path
- **WHEN** the caller gives `../../etc` as the plan id
- **THEN** the command says that it is not a plan id and reads no file

### Requirement: Origin holds the commit of the plan
After a fetch of `origin`, the command SHALL refuse a commit that the default branch, the head of the pull request of the plan's ref, or the branch of the plan's ref does not hold. An agent SHALL apply only a commit of the default branch, or at `full` the head of an open pull request whose head is the commit. The apply SHALL export that commit, never the working tree. In the phased form, `prepare` SHALL make the fetch and the check, and `agent` SHALL make no fetch.

#### Scenario: A commit that origin does not hold
- **WHEN** no ref of origin holds the commit of the plan
- **THEN** the command exits 1, names the commit, and exports nothing

#### Scenario: An agent and another branch
- **WHEN** an agent applies a plan of `--ref fix/k3s` that the default branch does not hold
- **THEN** the command exits 1 and says that an agent applies only a commit of the default branch

#### Scenario: An agent and the head of a pull request
- **WHEN** an agent at `full` applies a plan of `--ref pull/19/head`
- **THEN** the apply goes on when pull request 19 is open at the commit, and exits 1 when it is closed

#### Scenario: The phased form checks the hold once
- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit <sha> --phase prepare` and then `--phase agent` run on one `--work` folder
- **THEN** `prepare` fetches `origin` and writes the hold to `work/infra-state.json`, and `agent` starts no `git fetch` and applies the commit that `prepare` wrote

#### Scenario: The one-run form checks the hold itself
- **WHEN** `devops roadmap step infra-apply` runs with no `--phase`, or `devops infra apply` runs
- **THEN** `apply_saved_plan` fetches `origin` and checks the hold as before

### Requirement: An agent apply needs host key checks on
The command SHALL refuse an agent apply when the config or the inventory of the commit turns host key checks off, and name each setting, before any node step.

#### Scenario: The inventory turns host key checks off
- **WHEN** a host of the inventory sets `ansible_ssh_common_args` to `-o StrictHostKeyChecking=no` and an agent applies
- **THEN** the command exits 1, names `StrictHostKeyChecking=no`, and drains no node

### Requirement: The cluster is healthy before the apply
The command SHALL refuse the apply when a node of the kube context that is not the node of a host out of service is not Ready or has memory, disk or PID pressure, or when `prometheus.url` is set and a `severity="critical"` alert fires or the query gets no answer. A query that gets no answer after the attempts of `SERVICE_READ_RETRY` SHALL be a problem of the gate whose text holds the line of `ServiceRequestError`. The gate SHALL keep its own wait loop.

#### Scenario: A node with memory pressure
- **WHEN** node-2 has `MemoryPressure` before the apply
- **THEN** the command exits 1, names node-2 and `MemoryPressure`, and drains no node

#### Scenario: A critical alert
- **WHEN** `prometheus.url` is set and the alert `KubeNodeNotReady` with `severity="critical"` fires
- **THEN** the health gate names the alert

#### Scenario: Prometheus answers only after the uncordon
- **WHEN** Prometheus does not answer the first two queries of the alert wait after a host, each after all of its attempts, then answers with no alert
- **THEN** the wait ends with no problem

#### Scenario: Prometheus stays down
- **WHEN** Prometheus answers 503 to each attempt of the query of the critical alerts
- **THEN** the health gate has one problem that names Prometheus, `503` and `4 attempts`

### Requirement: The hosts with no disruptive class run together
The hosts of a plan with no disruptive class SHALL run together in one run, with no drain, before the disruptive hosts.

#### Scenario: Hosts with no disruptive class
- **WHEN** a plan has node-4 with no disruptive class and node-3 with one
- **THEN** node-4 runs first with no drain, then node-3 runs alone

### Requirement: One disruptive host at a time
Each disruptive host SHALL run alone in plan order. A host whose classes are all `service-restart-nodrain:<unit>` SHALL be cordoned and SHALL NOT drain. Each other disruptive host SHALL take the drain check and the drain with no `--force`. Every disruptive host SHALL then take a fresh check that must equal its plan, the run, the Ready, GPU and node-health waits, the critical-alert wait when `prometheus.url` is set, and the uncordon only of a node that was schedulable before.

#### Scenario: Two disruptive hosts
- **WHEN** a person applies a plan of node-2 and node-1, both disruptive
- **THEN** the steps are the drain check, the drain, the check, the run and the uncordon of node-1, then the same of node-2

#### Scenario: A node that was cordoned before
- **WHEN** node-3 is cordoned before the apply
- **THEN** the apply ends `ok` and node-3 stays cordoned

#### Scenario: A no-drain restart of a host
- **WHEN** a person applies a plan whose host node-3 holds only the class service-restart-nodrain:k3s-agent
- **THEN** the steps are the cordon of node-3, the fresh check, the run, Ready, the health of the nodes and the uncordon of node-3, with no drain check and no drain

#### Scenario: The dry run of a no-drain host
- **WHEN** a person runs `devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml --plan <plan id> --dry-run` on a plan whose host node-3 holds only the class service-restart-nodrain:k3s-agent
- **THEN** the listed steps hold the cordon of node-3 and no drain check and no drain

### Requirement: The drain waits for the grace period of each pod
The bound of the drain of a host SHALL be `infra.drain_timeout_seconds`, or the longest grace period of a pod that the drain evicts and 60 s, when that is longer.

#### Scenario: A pod with a long grace period
- **WHEN** node-3 has a pod of a ReplicaSet with a grace period of 660 s and the setting is 180 s
- **THEN** the drain of node-3 runs with `--timeout=720s`

### Requirement: The apply names the workloads that only the node can run
Before the drain check of a disruptive host, the command SHALL read the pods of its node, the PersistentVolumeClaims, the PersistentVolumes, the Nodes and the RuntimeClasses, and name each workload of a pod that the drain evicts and that cannot start on another node: a volume that only the node can mount, or a node constraint that matches only that node. The report and the audit record of the host SHALL hold them. The apply SHALL not stop for them.

#### Scenario: A Deployment with a local volume
- **WHEN** a pod of the Deployment `apps/roadmap` on node-3 mounts a claim whose volume only node-3 can mount
- **THEN** the apply ends `ok`, prints that `apps/roadmap (Deployment)` is down during the apply of node-3, and the audit record of node-3 holds it

#### Scenario: A node selector that matches one node
- **WHEN** an offline test calls `Cluster.down_during_apply` for node-3 with a pod whose `spec.nodeSelector` matches the labels of node-3 and no other node
- **THEN** `down_during_apply` names the workload of the pod

#### Scenario: A node selector that matches two nodes
- **WHEN** an offline test calls `Cluster.down_during_apply` for node-3 with a pod whose `spec.nodeSelector` matches the labels of node-3 and node-4
- **THEN** `down_during_apply` does not name the workload of the pod

#### Scenario: Required node affinity matches one node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose `spec.affinity.nodeAffinity.requiredDuringSchedulingIgnoredDuringExecution.nodeSelectorTerms` matches the labels of node-3 and no other node
- **THEN** the result names the workload of the pod

#### Scenario: Required node affinity matchFields names the node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose required node affinity term has `matchFields` `metadata.name In [node-3]`
- **THEN** the result names the workload of the pod

#### Scenario: A RuntimeClass selector matches one node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose `spec.runtimeClassName` names a RuntimeClass whose `scheduling.nodeSelector` matches the labels of node-3 and no other node
- **THEN** the result names the workload of the pod

#### Scenario: A DaemonSet pod with a node selector
- **WHEN** an offline test calls `pinned_workloads` with a DaemonSet pod whose node selector matches only node-3
- **THEN** the result does not name the workload of the pod

### Requirement: The waits go on through a gap of the API server
The waits for Ready and for health SHALL read again when a read fails, until `infra.node_ready_timeout_seconds` ends.

#### Scenario: The API server restarts
- **WHEN** kubectl fails 3 times after the run of the control-plane host
- **THEN** the apply ends `ok`

### Requirement: The first failure stops the apply
A drain check that fails SHALL stop the apply before the drain. A fresh check that differs from the plan SHALL stop it before the run of the host. A failed task, and a task that changed in the run and that the plan does not show as changed or unchecked, SHALL stop it. A wait or a health gate that does not pass SHALL stop it before the uncordon. A stop SHALL leave the node as the step left it, run no later host, and exit 1 with the host, the step and the reason.

#### Scenario: A blocked drain
- **WHEN** a PodDisruptionBudget blocks the drain check of node-3
- **THEN** the command exits 1, node-3 is not cordoned, and no drain runs

#### Scenario: A fresh check that differs
- **WHEN** the fresh check of node-3 shows one changed task less than the plan
- **THEN** the command exits 1 at the step `fresh check`, no run of node-3 starts, and node-3 stays cordoned

#### Scenario: An unplanned change
- **WHEN** the run of node-3 changes the task `Check if K3s agent binary exists`, which the plan does not show
- **THEN** node-3 stops at the step `run` with that task as unplanned and stays cordoned

#### Scenario: A health failure after a host
- **WHEN** node-4 is not Ready after the run of node-1
- **THEN** node-1 stops at the step `health` and stays cordoned, and node-2 does not run

### Requirement: Each apply writes an audit record
Each apply that passes the argument checks SHALL write one audit record `infra.apply` with its result (`ok`, `refused` or `stopped`), the caller and the level, with no secret and no path of a key, and add one to `devops_cli_infra_runs_total` with the repo, the command and the result. In the phased form, `agent` SHALL write none and `publish` SHALL write them once, from the apply report.

#### Scenario: The record of an agent apply
- **WHEN** an agent at `full` applies a plan of node-3
- **THEN** the details of the last audit record are the id, the caller `agent`, the tool `claude_code`, the level, the repo, the commit, the ref, the plan id, the playbook, the limit, the tags, the result, the reason, the hosts, the alerts that the health gate left out and the duration; node-3 has its node, disruptive classes, outcome, step, reason, two runner idents and the workloads that were down; and the record holds no name or folder of the key of `devops ssh`

#### Scenario: The record of a refusal
- **WHEN** an agent applies on a repo at `plan`
- **THEN** the last audit record has the result `refused` and the reason

#### Scenario: The phased form writes one record
- **WHEN** the three phases of `devops roadmap step infra-apply` run on one `--work` folder
- **THEN** `agent` calls `apply_saved_plan` with `record=False` and writes no audit record, and `publish` writes one record and adds one to `devops_cli_infra_runs_total`

#### Scenario: The CLI form and the one-run form write the record
- **WHEN** `devops infra apply` or the one-run form of the step finishes an apply
- **THEN** `apply_saved_plan` writes the record and the metric as before

### Requirement: A person approves the apply
Without `--auto-approve`, the command SHALL ask a person before any process starts, and an answer of no SHALL exit 1 with nothing changed.

#### Scenario: A person says no
- **WHEN** a person answers `n`
- **THEN** the command exits 1, says that the apply was not approved, and starts no process

### Requirement: The dry run starts no process
`--dry-run` SHALL start no process and send no request, also for an agent at `none`, and list the commands of the apply in order, with the hosts of the plan record when it reads.

#### Scenario: A dry run of a plan of two hosts
- **WHEN** an agent at `none` gives `--dry-run` for a plan of node-4 and node-3
- **THEN** the command exits 0, starts no process, and lists the run of node-4, then the steps of node-3

### Requirement: The health gate leaves out the alerts of the nodes out of service
The gate before the apply and the alert wait after each host SHALL leave out a firing critical alert whose label `node`, else whose label `instance`, names the node of a host out of service. The report SHALL name each alert that they left out, once, and the audit record SHALL hold it. An alert with no such label, or for a node in service, SHALL still stop the apply.

#### Scenario: The alert of a node out of service
- **WHEN** `prometheus.url` is set, node-5 is the node of a host of the offline group, and `NodeNotReady` with `node="node-5"` fires through the apply of node-3
- **THEN** the apply ends `ok`, prints one line that it left out `NodeNotReady` of node-5 because node-5 is out of service, and the audit record holds that line

#### Scenario: The alert of a node in service
- **WHEN** `prometheus.url` is set and `NodeNotReady` with `node="node-2"` fires before the apply
- **THEN** the command exits 1, names the alert, and drains no node

#### Scenario: An alert with no node label
- **WHEN** `prometheus.url` is set, node-5 is out of service, and `ClusterMetricsMissing` with no label `node` or `instance` fires
- **THEN** the health gate names the alert as a problem

### Requirement: Each host of the together run is one term of the limit
The limit of the run of the hosts with no disruptive class SHALL name each host and the offline exclusion as separate comma-separated terms, so the run reaches every host of the plan and no host of the group of hosts out of service.

#### Scenario: A together run of two hosts
- **WHEN** a plan holds node-1 and node-4 with no disruptive class and the offline group is `offline`
- **THEN** the limit of their run is `node-1.example.com,node-4.example.com,!offline`

#### Scenario: The dry run shows each together host as its own term
- **WHEN** a dry run of the apply command reads a plan whose together run holds node-1 and node-4
- **THEN** the request plan shows `node-1.example.com,node-4.example.com,!<offline group>`

#### Scenario: The audit record names each cluster of the window
- **WHEN** an apply opens a maintenance window for `llm/llm-gateway-db`
- **THEN** the audit record of the host names `llm/llm-gateway-db`

### Requirement: Level gate for infra apply step job
The `infra-apply` step job SHALL refuse an infra repo whose agent access level is below `safe`.

#### Scenario: Refuse plan level
- **WHEN** a merged pull request of an infra repo at level `none` or `plan` starts the step job
- **THEN** the job writes no plan, makes no apply, and reports that the level is too low.

### Requirement: Plan before apply in step job
The `infra-apply` step job SHALL save an infra plan for the merge commit before it applies that plan.

#### Scenario: Plan the merge commit
- **WHEN** the step job starts for a merged pull request at level `safe` or `full`
- **THEN** the job saves the plan for the merge commit and calls `apply_saved_plan` only with that plan.

### Requirement: Apply only an ok plan
The `infra-apply` step job SHALL apply only an infra plan that ended `ok`.

#### Scenario: Failed plan
- **WHEN** the plan for the merge commit ended `failed`
- **THEN** the job makes no apply and reports the failed plan.

### Requirement: Stop before own node and control-plane node
An agent apply, and so the `infra-apply` step job, SHALL stop before a disruptive host on the node of its own pod, and before a control-plane host with a disruptive class other than `service-restart-nodrain:<unit>`, and report a workstation run. An agent at `full` SHALL apply a control-plane host whose disruptive classes are all `service-restart-nodrain:<unit>`, as a person does.

#### Scenario: Own node in the plan
- **WHEN** the plan has a disruptive host that is the node of the step job pod
- **THEN** the job stops before that host, uncordons no node, and posts a message that names the host and the workstation run.

#### Scenario: A drain or a reboot of the control-plane node
- **WHEN** an agent at `full` applies a plan whose control-plane host holds `service-restart:demo` or `reboot`
- **THEN** the command exits 1, the host stops at the step `drain check` with a reason that names the control-plane node, the no-drain restart and the workstation run, and no node changes

#### Scenario: A no-drain restart of the control-plane node
- **WHEN** an agent at `full` applies a plan whose control-plane host node-1 holds only `service-restart-nodrain:demo`
- **THEN** the apply ends `ok` with the steps cordon node-1, the check of node-1, the run of node-1 and uncordon node-1

#### Scenario: An agent at safe and a no-drain restart of the control-plane node
- **WHEN** an agent at `safe` applies that plan
- **THEN** the command exits 1, says that the apply needs `full`, and starts no process

### Requirement: One comment per merge
The `infra-apply` step job SHALL post exactly one comment on the merged pull request for each merge.

#### Scenario: Comment with result and audit record
- **WHEN** the step job finishes
- **THEN** it posts one comment with the result and the audit record, with a hidden marker keyed by the merge commit.

#### Scenario: Deduplicate comments
- **WHEN** the step job runs again for the same merge commit
- **THEN** it edits the existing comment instead of posting a new one.

### Requirement: One issue per failure
The `infra-apply` step job SHALL open or update one issue in the infra repo when an apply fails or stops.

#### Scenario: Issue on failure
- **WHEN** the step job fails or stops
- **THEN** it opens or updates an issue in the infra repo with the failure details.

### Requirement: Emit one infra_apply result line per apply
Each `devops infra apply` run SHALL log one `RoadmapJob.INFRA_APPLY` result line via `log_job_result` with `applied` for `ApplyResult.OK` or `failed` for `REFUSED`/`STOPPED`, carrying `repo`, `item` (pull request number when run from `roadmap step infra-apply`, else `None`), `playbook`, `hosts`, `changed`, `retries`, and no host name or address (#8500). In the phased form, the `publish` phase SHALL log the line once, and the `agent` phase SHALL log none.

#### Scenario: Apply ends ok or stops
- **WHEN** `apply_saved_plan` finishes `ok` or stops/refuses in the CLI form or in the one-run form
- **THEN** `log_job_result` receives one `INFRA_APPLY` call with `applied` or `failed`, `playbook`, `hosts`, `changed`, and `retries`

#### Scenario: The phased form logs the line in publish
- **WHEN** the three phases run on one `--work` folder
- **THEN** the `agent` phase makes no `log_job_result` call, and the `publish` phase makes one `INFRA_APPLY` call with the same fields

### Requirement: The infra-apply step takes a phase and a run folder

`devops roadmap step infra-apply` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and `--phase` SHALL have no value `all`. A phase with no `--work` SHALL exit 1. With no `--phase`, one process SHALL run the plan and the apply on the configured checkout (`resolve_target`) and post the comment, with no clone.

#### Scenario: Each container of an infra-apply runner Job accepts its args

- **WHEN** a test builds the Job of `infra_apply_unit` with `runner_job` from the phased CronJob, and parses the args of each container with click `make_context` and no `resilient_parsing`
- **THEN** `prepare`, `agent` and `publish` each parse with no `NoSuchOption`, and each gets its own `--phase`

#### Scenario: A phase needs a run folder

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit <sha> --phase prepare` runs with no `--work`
- **THEN** the command exits 1, names `--work`, and clones nothing

#### Scenario: The one-run form reads the configured checkout

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit main` runs with no `--phase`
- **THEN** the command reads the repository through `resolve_target`, fetches `origin` in that checkout, starts no `git clone`, and writes no `work/infra` folder

### Requirement: The infra-apply agent phase holds no GitHub credential

The agent phase SHALL clear the dumpable flag of its process before it runs a playbook, and SHALL refuse to start when its environment holds the App private key, `GH_TOKEN` or `GITHUB_TOKEN`.

#### Scenario: The agent phase refuses a GitHub token

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit <sha> --phase agent` starts with `GH_TOKEN` in its environment
- **THEN** the command exits 1, names `GH_TOKEN`, and runs no playbook

### Requirement: The infra-apply prepare phase clones the commit

`prepare` SHALL clone the infra repository at the ref or commit that `--commit` names, which may be a branch, a pull request head or a commit SHA, into `work/infra` of the run folder with the App key. It SHALL refuse a commit that `origin` does not hold, write the commit and the origin hold to `work/infra-state.json`, and run no playbook.

#### Scenario: The prepare phase refuses a commit that origin does not hold

- **WHEN** `--commit` names a commit that no ref of `origin` holds, and `devops roadmap step infra-apply --repo example/infra --pull 1 --commit <sha> --phase prepare --work <folder>` runs
- **THEN** the command exits 1, names the commit, and starts no `ansible-runner`

### Requirement: The infra-apply agent and publish phases apply the plan and write the line

The agent phase SHALL plan and apply the plan on the clone of `prepare` with no GitHub request, and SHALL write the plan, commit, apply report and counts to `out/infra-apply.json`. On a refused or stopped apply, `agent` SHALL still write that report and exit 0 so `publish` runs. `publish` SHALL post the comment, write the audit record, metric and `infra_apply` line, manage the failure issue, and exit 1 on failure. Each phase SHALL write the result lines that it logs to the stderr of the command.

#### Scenario: The three phases give the result of one run

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit main` runs with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder, with doubled outputs of git, Ansible and `kubectl`
- **THEN** each phase exits 0, `prepare` starts only the clone and the fetch, `publish` posts the comment and the result line of one run with no `--phase`, and the agent phase sends no GitHub request and clears the dumpable flag of its process

#### Scenario: A refused or stopped apply is recorded by publish

- **WHEN** `apply_saved_plan` refuses in `check_plan` or raises mid-change during the `agent` phase
- **THEN** `agent` writes the `REFUSED` or `STOPPED` report to `out/infra-apply.json` and exits 0, and `publish` posts the comment, writes the audit record and `infra_apply` result line, opens the failure issue, and exits 1

#### Scenario: Publish writes the infra_apply result line

- **WHEN** the `publish` phase writes the `infra_apply` line of an apply report and a test applies `RESULT_LINE_SELECTOR` to that line
- **THEN** the stderr of the command holds the line one time, and the selector matches the line, whose `container` is `publish` and whose `job` is `infra_apply`

#### Scenario: Publish refuses an apply report of another repository

- **WHEN** `out/infra-apply.json` holds a plan or report of another repository or an unknown key
- **THEN** `publish_infra_apply` raises `PhaseOutputError` that names the file, and posts no comment

#### Scenario: The agent phase needs the SSH key

- **WHEN** the agent phase starts and no file of `ssh.key_dir` or `ANSIBLE_SSH_PRIVATE_KEY_FILE` is a key of the infra repo prefix
- **THEN** the command exits 1, names the folder and Secret `devops/infra-ssh-key`, and runs no playbook

### Requirement: Each phase of infra-apply obeys the access level and a dry run

Each phase of `devops roadmap step infra-apply` SHALL check the agent access level of the repository first. Below `safe`, the phase SHALL exit 0, print the refusal, and clone, fetch and post nothing. With `--dry-run`, a phase SHALL list its requests and send none.

#### Scenario: A phase of a repository below the level

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit main --phase prepare`, `--phase agent` or `--phase publish` runs for a repository with `agent_access: none`
- **THEN** the phase exits 0, starts no process, sends no GitHub request, and creates no run folder

#### Scenario: A phase with a dry run

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit main --phase prepare --work <folder> --dry-run` runs
- **THEN** the command lists the clone and the fetch, starts no process, and sends no GitHub request

### Requirement: Scoped identity and cluster access for the infra-apply agent
The `infra-apply` runner Job SHALL use ServiceAccount `devops-cli-infra-apply` (`automountServiceAccountToken: false`) with least-privilege RBAC for `src/devops_cli/infra/nodes.py` (including `get` and `list` on `runtimeclasses` in `node.k8s.io`), a projected 3600-second token volume (`infra-token`), and ConfigMap volume `kubeconfig`, mounted read-only with `KUBECONFIG` on `agent` only.

#### Scenario: Only the infra-apply agent receives cluster access
- **WHEN** `runner_job` builds Jobs from `cronjob-runner.yaml` for `infra-apply` and for other runner rows
- **THEN** only `infra-apply` uses ServiceAccount `devops-cli-infra-apply`, adds volumes `infra-token` and `kubeconfig`, and mounts them read-only with `KUBECONFIG=/etc/devops-cli/kubeconfig/config` on `agent` only; `prepare`, `publish`, and every other row keep `devops-cli` with no cluster access

#### Scenario: Every kubectl get in infra/nodes.py is covered by the ClusterRole
- **WHEN** `test_every_kubectl_get_in_cluster_is_allowed_by_infra_apply_rbac` parses every `("get", ...)` tuple in `src/devops_cli/infra/nodes.py` and checks `ClusterRole/devops-cli-infra-apply`
- **THEN** every required resource and verb (including `list` on `node.k8s.io/runtimeclasses`) is permitted

#### Scenario: New manifests pass Kubernetes schema validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on `k8s/devops`
- **THEN** the command exits 0 with no schema errors for the RBAC, kubeconfig ConfigMap, NetworkPolicy, and admission policy manifests

### Requirement: Admission policy and egress isolation for infra-apply
ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL admit `devops-cli-infra-apply`, `infra-token`, `kubeconfig`, and `KUBECONFIG` solely on `agent` of `roadmap-infra-apply` Jobs, NetworkPolicy `runner-infra-apply-apiserver-egress` SHALL permit TCP 6443 egress solely to `roadmap-infra-apply` Job pods, and the rendered Service ConfigMap SHALL set `kube_context: in-cluster` on every `infra.repos` entry.

#### Scenario: Admission policy enforces row and container boundaries
- **WHEN** `roadmap-service-jobs` CEL validations evaluate the built `infra-apply`, `infra-plan`, and `implement` Jobs and tampered variants
- **THEN** real Jobs pass every validation, while `devops-cli-infra-apply`, `infra-token`, `kubeconfig`, or `KUBECONFIG` on another row or container and `devops-cli` on `infra-apply` are refused

#### Scenario: Service ConfigMap writes in-cluster kube context
- **WHEN** `render_devops_configmap_content` renders `infra.repos` entries
- **THEN** each rendered entry carries `kube_context: in-cluster` and omits any local workstation context name

### Requirement: The apply reports a failed read of pinned-workload inputs
The command SHALL return one problem line with the `apply_pinned_unread` message when the read of the nodes, the RuntimeClasses, the PersistentVolumeClaims or the PersistentVolumes fails before the drain check.

#### Scenario: Node read fails
- **WHEN** an offline test calls `Cluster.down_during_apply` and the `kubectl get nodes -o json` read fails
- **THEN** the result is one line with the `apply_pinned_unread` message

#### Scenario: RuntimeClass read fails
- **WHEN** an offline test calls `Cluster.down_during_apply` and the `kubectl get runtimeclasses.node.k8s.io -o json` read fails
- **THEN** the result is one line with the `apply_pinned_unread` message

### Requirement: A failed node read stops an agent apply at drain check
An agent apply SHALL read the node of a disruptive host before it judges the agent guards. When that read has a problem, the apply SHALL stop the host at its first change step, `drain check`, or `cordon` for a host with no drain, with the read problem as the reason, and SHALL change no node.

#### Scenario: The first node read fails and the next read would succeed
- **WHEN** an offline test gives the cluster a fake whose first read of the node of the host has a problem and whose next read returns that node, and an agent at `full` applies a plan with a `reboot` on that node
- **THEN** the apply exits 1, the host stops at the step `drain check` with the read problem as the reason, and the fake records no cordon, no drain, no drain check and no run of the host

#### Scenario: The node read of a host with no drain fails
- **WHEN** an agent at `full` applies a plan of a host whose disruptive class is `service-restart-nodrain:demo`, and the first read of the node of the host has a problem
- **THEN** the apply exits 1, the host stops at the step `cordon` with the read problem as the reason, and the fake records no cordon

### Requirement: One node read feeds the control-plane guard
An agent apply SHALL read the node of a disruptive host one time before the agent guards and SHALL judge the control-plane role from the document of that read. The apply SHALL make no other read of that node before its first change step.

#### Scenario: The control-plane guard uses the document of the single read
- **WHEN** an offline test gives the cluster a fake that counts the reads of the node of the host and returns a document of a control-plane node, and an agent at `full` applies a plan with a `reboot` on that node
- **THEN** the apply exits 1, the host stops at the step `drain check` with the control-plane reason, and the fake records one read of that node and no cordon

### Requirement: A failed pod read stops an agent apply
An agent apply SHALL stop a host when the read of the pod of the process has a problem, and SHALL report that problem as the reason. That answer SHALL be different from the answer that the process runs in no pod.

#### Scenario: The pod read has a problem
- **WHEN** an offline test gives the cluster a fake whose read of the pod has a problem other than `pods "<name>" not found` for that pod, and an agent at `full` applies a plan of a disruptive host that is not a control-plane node
- **THEN** the apply exits 1, the host stops at the step of its first change with the problem of the pod read as the reason, and the fake records no cordon, no drain, no drain check and no run of the host

### Requirement: An agent in no pod still applies
An agent apply SHALL pass the own-node guard when the process runs in no pod, and SHALL go on to the drain check of a disruptive host that is not a control-plane node. A read of the pod SHALL answer that the process runs in no pod when the process names no pod and when the cluster holds no pod of that name.

#### Scenario: The process names no pod
- **WHEN** an offline test sets neither `POD_NAME` nor `HOSTNAME`, and an agent at `full` applies a plan of a disruptive host that is not a control-plane node
- **THEN** the apply passes the guards and records the drain check of that node (`kubectl drain --dry-run=server`)

#### Scenario: The cluster holds no pod of the name of the process
- **WHEN** an offline test gives the cluster a fake whose pod read reports `pods "<name>" not found` for that pod, and an agent at `full` applies that plan
- **THEN** the apply passes the guards and records the drain check of that node

#### Scenario: The pod read gives the node of the process
- **WHEN** an offline test gives the cluster a fake whose pod read of the named pod gives the node of the host, and an agent at `full` applies a plan of a disruptive host on that node
- **THEN** the apply exits 1, the host stops at the step of its first change with the own-node reason, and the fake records no cordon and no drain
