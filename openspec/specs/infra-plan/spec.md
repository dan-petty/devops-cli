# infra-plan Specification

## Purpose
How `devops infra plan` runs a playbook of an infra repo in check mode at one commit that `origin` holds, shows for each host the changed tasks, the disruptive classes, the unchecked tasks and the hidden diffs, and keeps the plan record whose id the apply checks.

## Requirements

### Requirement: The plan reads one commit of origin
`devops infra plan <repo> <playbook>` SHALL export the tracked files of one commit that `origin` holds, by default the head of the default branch, with `--ref` a branch of `origin` or `pull/<number>/head`, into the project folder of a new private data folder under `<data dir>/infra/<owner>/<name>/plans/` with mode 0700. It MUST NOT read the working tree of the checkout.

#### Scenario: The head of a pull request
- **WHEN** a person plans with `--ref pull/19/head`
- **THEN** the command fetches `refs/pull/19/head` from `origin`, exports the commit of `FETCH_HEAD`, and the plan records the ref `pull/19/head` and that commit

#### Scenario: A branch that origin does not hold
- **WHEN** a person plans with `--ref no-such-branch` and `origin` holds no such branch
- **THEN** the command exits 1, names the ref, and exports nothing

### Requirement: The plan runs the playbook in check mode
The command SHALL run `ansible-runner run` with `--check --diff -v`, the inventory of the profile, `--tags` when given, the SSH key as `ansible_ssh_private_key_file`, the repo's `ansible.cfg` and host key checks on. Before the run it SHALL install the pinned collections of the discovered requirements file (`collections/requirements.yml` or `collections/requirements.yaml`) once for each version of that file.

#### Scenario: The run options
- **WHEN** a person plans `ansible/playbooks/03_k3s.yaml` with `--limit node-5.example.com --tags k3s`
- **THEN** `ansible-galaxy collection install` runs before `ansible-runner`, and `ansible-runner` gets `--playbook ansible/playbooks/03_k3s.yaml`, `--limit node-5.example.com:!offline`, the command line `--check --diff -v -i ansible/inventory/hosts.yaml --tags k3s -e ansible_ssh_private_key_file=<key>` and `ANSIBLE_HOST_KEY_CHECKING=True`

#### Scenario: The collections install once
- **WHEN** a person plans twice at the same commit
- **THEN** `ansible-galaxy` runs once and `ansible-runner` runs twice

#### Scenario: A playbook outside the repo
- **WHEN** a person plans `../outside.yaml`
- **THEN** the command exits 1, says that it is not a playbook file of the infra repo, and starts no `ansible-runner`

#### Scenario: Plan on a YAML-only repository
- **WHEN** the project has only `collections/requirements.yaml` and no `collections/requirements.yml`
- **THEN** the install step installs the pinned collections from `collections/requirements.yaml`

#### Scenario: The key of the runner Job
- **WHEN** `ANSIBLE_SSH_PRIVATE_KEY_FILE` names a file and a person plans a playbook
- **THEN** `ansible-runner` gets `-e ansible_ssh_private_key_file=<that file>`, and no key of `ssh.key_dir` is read

#### Scenario: The key of `devops ssh`
- **WHEN** `ANSIBLE_SSH_PRIVATE_KEY_FILE` is not set and a person plans a playbook
- **THEN** `ansible-runner` gets the newest key of `ssh.key_dir` that `devops ssh` makes

### Requirement: No host of the offline group is in the limit
The host pattern of the run SHALL be the `--limit`, else `all`, followed by `!<offline group>` as a term of its own when the profile names a group of hosts out of service: the term is joined with a comma when the limit holds a comma, and with a colon when it holds none.

#### Scenario: A limit that names an offline host
- **WHEN** the limit is `node-5.example.com` and the offline group is `offline`
- **THEN** the host pattern is `node-5.example.com:!offline`

#### Scenario: A comma limit names each host and the offline group as its own term
- **WHEN** the limit is `node-1.example.com,node-2.example.com` and the offline group is `offline`
- **THEN** the host pattern is `node-1.example.com,node-2.example.com,!offline`

#### Scenario: The dry run shows the pattern of a comma limit
- **WHEN** a dry run of the plan command names the limit `node-1.example.com,node-2.example.com` and the offline group `offline`
- **THEN** the request plan shows the limit `node-1.example.com,node-2.example.com,!<offline group>`

### Requirement: The plan of each host comes from the job events
The command SHALL read host order from `ansible-playbook --list-hosts` (with playbook, inventory sources, `--limit`, and `--tags`), exit 1 without saving a plan if that command fails, and read `artifacts/<ident>/job_events/*.json` in counter order to give each host's changed tasks, unchecked tasks, failed/unreachable tasks, and disruptive classes in play order.

#### Scenario: The k3s agent role
- **WHEN** the recorded run of the k3s agent role changes the agent config template with `diff: false` and the `systemd` task with the rendered state `restarted`, and reads the join token with `no_log`
- **THEN** the host has exactly two changes, the template with the diff hidden and the `systemd` task, and the disruptive class `service-restart:k3s-agent`

#### Scenario: A reboot
- **WHEN** the recorded run of node-2 runs `ansible.builtin.reboot`
- **THEN** node-2 has the disruptive class `reboot`

#### Scenario: Play order in plan
- **WHEN** `ansible-playbook --list-hosts` lists `zeta.example.com` before `alpha.example.com`
- **THEN** `plan.hosts` lists `zeta.example.com` before `alpha.example.com`

#### Scenario: Host-order failure
- **WHEN** `ansible-playbook --list-hosts` exits non-zero
- **THEN** the plan command exits 1 naming `ansible-playbook --list-hosts` and saves no plan

### Requirement: Hidden diffs and unchecked tasks
A change SHALL have its diff hidden when its result holds an empty diff (`diff: false`) or is censored (`no_log`). A `no_log` result SHALL count as a change only when host stats count more changes than shown. A skipped task or item SHALL be unchecked, except when its skip result names a false `when` item (`false_condition`) or a false condition `skip_reason` that does not name `ansible_check_mode`.

#### Scenario: Changes, skips and a handler
- **WHEN** the recorded run of node-1 changes a template with a diff, a copy with `diff: false` and a `no_log` copy that the stats count, skips a `command` in check mode and a `command` with a false `when`, and runs the notified restart handler
- **THEN** node-1 has four changes, the copy and the `no_log` copy with the diff hidden, one unchecked `command`, and the disruptive class `service-restart:demo`

#### Scenario: A skip by a when that names check mode
- **WHEN** the recorded run of node-5 changes a copy, skips a `command` by `when: not (ansible_check_mode and demo_source is changed)`, skips one item of a loop by a `when` that names `ansible_check_mode`, and skips a `command` whose first false `when` item is `demo_restart_due | default(false)`
- **THEN** node-5 has one change, and the `command` and the loop are unchecked, but the last `command` is not

#### Scenario: Meta end_host skip event
- **WHEN** A test passes to `host_plans` a `runner_on_skipped` event for host `node1.example.com`. Its `stdout` holds `skipping: [node1.example.com] => {"skip_reason": "end_host conditional evaluated to False, continuing execution for node1.example.com"}` and no `false_condition`.
- **THEN** The host plan of `node1.example.com` holds no unchecked task.

#### Scenario: The second callback line
- **WHEN** A test passes to `host_plans` a `runner_on_skipped` event whose `stdout` holds `skipping: [node1.example.com] => {"changed": false, "skip_reason": "Conditional result was False", "skipped": true}`.
- **THEN** The host plan of `node1.example.com` holds no unchecked task.

### Requirement: The disruptive classes
A changed `ansible.builtin.reboot` SHALL be `reboot`. A changed `kubernetes.core.k8s_drain` that drains SHALL be `drain`. A changed `systemd`, `systemd_service` or `service` task that restarts, reloads or stops SHALL be `service-restart:<unit>`, `service-restart-nodrain:<unit>` when `devops_infra_restart_nodrain_units` lists the unit, and none when `devops_infra_nondisruptive_units` lists it. A service result with no arguments SHALL be disruptive, and a templated list SHALL list no unit.

#### Scenario: A unit that does not disrupt the host
- **WHEN** node-1 sets `devops_infra_nondisruptive_units: [demo]`
- **THEN** the restart of `demo` is a change of node-1 with no disruptive class

#### Scenario: A start and a cordon
- **WHEN** a changed systemd_service task has the state started, or a changed k8s_drain task has the state cordon
- **THEN** the change has no disruptive class

#### Scenario: A unit that the host lists for a no-drain restart
- **WHEN** node-3 lists the unit k3s-agent in `devops_infra_restart_nodrain_units`, and the playbook restarts that unit
- **THEN** the plan of node-3 holds the class service-restart-nodrain:k3s-agent and no other disruptive class

#### Scenario: A templated list of no-drain units
- **WHEN** the host variable `devops_infra_restart_nodrain_units` holds `{{ units }}`
- **THEN** the plan lists no unit and every restart stays disruptive

### Requirement: The plan record and its id
The command SHALL save `plan.json` with the repo, the ref, the commit, the playbook, the limit, the host pattern, the tags, the inventory hash, the status, the error and the plan of each host, in `plans/<id>/` with the runner artifacts, and remove the export. The id SHALL be the SHA-256 of the canonical JSON of these facts, without the time, the runner ident and the folder. The record SHALL hold no version of the Ansible tool environment.

#### Scenario: The same events
- **WHEN** the same recorded events give two plans at the same commit and limit
- **THEN** both plans have the same id

#### Scenario: Another commit or limit
- **WHEN** two plans differ only in the commit or in the limit
- **THEN** their ids differ

### Requirement: A failed run is a failed plan
A failed task, an unreachable host, a run that passed its time limit or a run that ended with another status than `successful` SHALL mark the plan `failed`, and the command SHALL keep its record and exit 1.

#### Scenario: A failed task
- **WHEN** the recorded run fails a task on node-4
- **THEN** the plan is `failed`, node-4 names the task and its message, the record is saved, and the command exits 1

### Requirement: An agent needs the level plan
An agent caller SHALL be refused with the error code `INFRA_ACCESS_REFUSED` when the agent access level of the repo is below `plan`, before any process starts.

#### Scenario: An agent on a repo at none
- **WHEN** an agent plans on a repo at `none`
- **THEN** the command exits 1, names the level `plan` and the setting `infra.repos[].agent_access`, and starts no process

### Requirement: Output formats and the dry run
The command SHALL print a title, read commit, host-sorted tables of hosts and tasks, disruptive apply order in the footer when applicable, and plan id (`--format table`), or the plan model (`json`/`yaml`). With `--dry-run` it SHALL start no process, even at `none`, and list the read, inventory, collection install, check-mode run, and save requests.

#### Scenario: A dry run of a branch
- **WHEN** an agent runs the command with `--ref fix/k3s --dry-run` on a repo at `none`
- **THEN** the command exits 0, starts no process, and lists the requests in order

#### Scenario: Report table name order and apply order
- **WHEN** `plan.hosts` holds disruptive hosts `zeta.example.com` then `alpha.example.com`
- **THEN** the host table rows show `alpha.example.com` before `zeta.example.com`, and the footer names `zeta.example.com` before `alpha.example.com` as the apply order

### Requirement: The run output has no color
Every `ansible-runner` run of a playbook, the plan, the fresh check and the run of an apply, SHALL get `ANSIBLE_NOCOLOR=True` and `ANSIBLE_FORCE_COLOR=False` in its environment, also when the repo's `ansible.cfg` sets `force_color`, so the event text and the plan of a host are the same in a color terminal and with no terminal. A skip result that does not read as JSON, such as a result with color codes, SHALL stay unchecked.

#### Scenario: The environment of the plan run
- **WHEN** a person plans `ansible/playbooks/03_k3s.yaml`
- **THEN** `ansible-runner` gets `ANSIBLE_NOCOLOR=True` and `ANSIBLE_FORCE_COLOR=False`

#### Scenario: A plan with no terminal and its apply in a color terminal
- **WHEN** a person plans node-3 with no `TERM`, and applies the plan with `TERM=xterm-256color`
- **THEN** each `ansible-runner` run gets `ANSIBLE_NOCOLOR=True` and `ANSIBLE_FORCE_COLOR=False`, the fresh check of node-3 equals the plan, and the apply exits 0

#### Scenario: A skip result in color
- **WHEN** the recorded run in a color terminal skips a task of node-1 and a task of node-3 by a false `when`, with the color codes around the text of each skip
- **THEN** each of the two tasks is unchecked, and the rest of the plan of each host equals the plan of the run with no terminal

### Requirement: A plan record with an unknown field is planned again
A plan record with a field that the model does not name SHALL NOT read, and `devops infra apply` SHALL refuse it and say to plan again. A record from before #4363 names the field `ansible_core` of the pinned install.

#### Scenario: A record from before #4363
- **WHEN** `devops infra apply` names a plan whose record holds the field `ansible_core`, as a plan of the pinned install did
- **THEN** the apply refuses the record, says to plan again, and runs no host

### Requirement: One plan job per pull request head
A `pull_request` `synchronize` delivery for an open infra pull request SHALL create exactly one `infra-plan` Job for that head.

#### Scenario: Two deliveries for one head create one Job
- **WHEN** `uv run pytest tests/server/test_server_infra_plan.py -q` runs with two `synchronize` deliveries for the same pull request head
- **THEN** the launcher creates one `infra-plan` Job with the repository, the pull request number and the head, and the second delivery gets the existing unit

### Requirement: Plan comment is one and updates
The `infra-plan` step SHALL post one plan comment with the marker `<!-- devops roadmap infra-plan -->` and SHALL edit that comment on the next push.

#### Scenario: Second run edits the first comment
- **WHEN** `uv run pytest tests/roadmap/steps/test_roadmap_step_infra_plan.py -q` runs the step twice with a fake GitHub client
- **THEN** the first run creates one comment with the marker, and the second run edits that comment and creates no other

### Requirement: Access level gates the plan step
The `infra-plan` step SHALL run only when the agent access level of the infra repo is `plan` or higher.

#### Scenario: Repo at none gets no plan
- **WHEN** `uv run pytest tests/roadmap/steps/test_roadmap_step_infra_plan.py -q` runs with an infra repo at level `none`
- **THEN** the step exits 0, posts no plan comment, and records that `infra.repos[].agent_access` refused the run

### Requirement: The infra-plan step takes a phase and a run folder

`devops roadmap step infra-plan` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and `--phase` SHALL have no value `all`. A phase with no `--work` SHALL exit 1. With no `--phase`, one process SHALL run the plan on the configured checkout (`resolve_target`) and post the comment, with no clone.

#### Scenario: Each container of an infra-plan runner Job accepts its args

- **WHEN** a test builds the Job of `infra_plan_unit` with `runner_job` from the phased CronJob, and parses the args of each container with click `make_context` and no `resilient_parsing`
- **THEN** `prepare`, `agent` and `publish` each parse with no `NoSuchOption`, and each gets its own `--phase`

#### Scenario: A phase needs a run folder

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase prepare` runs with no `--work`
- **THEN** the command exits 1, names `--work`, and clones nothing

#### Scenario: The one-run form reads the configured checkout

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main` runs with no `--phase`
- **THEN** the command reads the repository through `resolve_target`, fetches `origin` in that checkout, starts no `git clone`, and writes no `work/infra` folder

### Requirement: The infra-plan agent phase holds no GitHub credential

The agent phase SHALL clear the dumpable flag of its process before it runs a playbook, and SHALL refuse to start when its environment holds the App private key, `GH_TOKEN` or `GITHUB_TOKEN`.

#### Scenario: The agent phase refuses a GitHub token

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase agent` starts with `GH_TOKEN` in its environment
- **THEN** the command exits 1, names `GH_TOKEN`, and runs no playbook

### Requirement: The infra-plan prepare phase clones the ref

`prepare` SHALL clone the infra repository at the ref or commit that `--head` names, which may be a branch, a pull request head or a commit SHA, into `work/infra` of the run folder with the App key, and SHALL write the ref and the commit to `work/infra-state.json`. It SHALL run no playbook.

#### Scenario: The prepare phase clones a commit SHA

- **WHEN** `--head` names a commit SHA that `origin` holds, and `devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase prepare --work <folder>` runs
- **THEN** `prepare` fetches the commit, checks it out in `work/infra`, writes its SHA to `work/infra-state.json`, and starts no `ansible-runner`

### Requirement: The infra-plan agent and publish phases read the clone and the plan

The agent phase SHALL run the plan on the clone of `prepare` with the SSH key and no GitHub request, and SHALL write the plan and the commit that it read to `out/infra-plan.json`. `publish` SHALL read the plan as data with a size limit, refuse a plan of another repository, and post or update the marked comment as one run does.

#### Scenario: The three phases give the result of one run

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main` runs with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder, with doubled outputs of git and Ansible
- **THEN** each phase exits 0, `prepare` starts only the clone and the fetch, `publish` posts the comment of one run with no `--phase`, and the agent phase sends no GitHub request and clears the dumpable flag of its process

#### Scenario: Publish refuses a plan of another repository

- **WHEN** `out/infra-plan.json` holds a plan of another repository or an unknown key
- **THEN** `publish_infra_plan` raises `PhaseOutputError` that names the file, and posts no comment

#### Scenario: The agent phase needs the SSH key

- **WHEN** the agent phase starts and no file of `ssh.key_dir` or `ANSIBLE_SSH_PRIVATE_KEY_FILE` is a key of the infra repo prefix
- **THEN** the command exits 1, names the folder and Secret `devops/infra-ssh-key`, and runs no playbook

### Requirement: Each phase of infra-plan obeys the access level and a dry run

Each phase of `devops roadmap step infra-plan` SHALL check the agent access level of the repository first. Below `plan`, the phase SHALL exit 0, print the refusal, and clone, fetch and post nothing. With `--dry-run`, a phase SHALL list its requests and send none.

#### Scenario: A phase of a repository below the level

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase prepare`, `--phase agent` or `--phase publish` runs for a repository with `agent_access: none`
- **THEN** the phase exits 0, starts no process, sends no GitHub request, and creates no run folder

#### Scenario: A phase with a dry run

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase prepare --work <folder> --dry-run` runs
- **THEN** the command lists the clone and the fetch, starts no process, and sends no GitHub request

### Requirement: The collection install runs with no git prompt

`install_collections` SHALL start `ansible-galaxy collection install` with `GIT_TERMINAL_PROMPT=0` in the environment of the tool, so git fails at once instead of waiting on a credential prompt. `install_requirements` SHALL take an optional environment that it merges over the environment of the repo's `ansible.cfg`, with `ANSIBLE_COLLECTIONS_PATH` of the target folder above it. `devops infra onboard` SHALL pass no environment, so the install of a person keeps its prompt.

#### Scenario: The environment of the install

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement, and `ansible-galaxy` exits 0
- **THEN** the recorded environment of the `ansible-galaxy` call holds `GIT_TERMINAL_PROMPT=0`

#### Scenario: The onboard install passes no git key

- **WHEN** a test runs the roles row of `devops infra onboard` on a repository that pins a collection, with `ansible-galaxy` doubled to exit 0
- **THEN** the recorded environment of the `ansible-galaxy` call holds no `GIT_TERMINAL_PROMPT`

#### Scenario: The install of a person keeps its prompt

- **WHEN** a test calls `install_requirements` once with no environment and once with `GIT_TERMINAL_PROMPT=0` in the environment, and `ansible-galaxy` exits 0
- **THEN** the first recorded call holds no `GIT_TERMINAL_PROMPT`, the second holds `0`, and each call holds `ANSIBLE_COLLECTIONS_PATH` of the target folder

### Requirement: A failed install of a Git collection names the supported sources

A Git collection SHALL install only when its remote needs no credential. When the install fails or times out and the requirements file holds a Git requirement, `install_collections` SHALL raise `InfraReadError` whose message names the identifier of each Git requirement, ADR 0061, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs` and `type: url`.

#### Scenario: A private Git remote fails

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement named `community.private`, and `ansible-galaxy` exits 1 with `fatal: could not read Username`
- **THEN** the raised `InfraReadError` holds `community.private`, `ADR 0061`, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs`, `type: url`, the exit code 1 and that last line

#### Scenario: A private Git remote times out

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement named `community.private`, and the install raises `subprocess.TimeoutExpired` with 600 s
- **THEN** the raised `InfraReadError` holds `community.private`, `ADR 0061`, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs`, `type: url` and `600`

### Requirement: A failed install with no Git collection keeps its error

`install_collections` SHALL raise an `InfraReadError` when the install fails or times out and the requirements file holds no Git requirement: the error of the failed install, or the timeout in seconds. It SHALL name no collection source.

#### Scenario: A Galaxy collection fails

- **WHEN** a test calls `install_collections` on a project whose requirements file holds only `type: galaxy` requirements, and `ansible-galaxy` exits 1 with `ERROR! Failed to resolve the requested dependencies`
- **THEN** the raised `InfraReadError` holds `ansible-galaxy collection install stopped with exit code 1` and that line, and holds no `ADR 0061`

#### Scenario: A Galaxy collection times out

- **WHEN** a test calls `install_collections` on a project whose requirements file holds only `type: galaxy` requirements, and the install raises `subprocess.TimeoutExpired` with 600 s
- **THEN** the raised `InfraReadError` holds `600` and holds no `ADR 0061`

### Requirement: A collection of a Git remote that installs is kept

`install_collections` SHALL return the folder of the install, keyed by the SHA-256 of the requirements file, when the install succeeds, also when the requirements file holds a `type: git` requirement.

#### Scenario: A public Git remote installs

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement, and `ansible-galaxy` exits 0
- **THEN** the function returns the install folder of that version of the requirements file, and the tool records one `ansible-galaxy collection install` call

### Requirement: The requirements file gives the Git collections

`git_collection_names` SHALL return the identifier of each Git requirement of the top-level `collections:` list of a collection requirements file, as `ansible-galaxy` resolves it, and of no other requirement. It SHALL skip an entry that is neither a mapping nor a string, and give no name for a file that does not read as that mapping.

#### Scenario: What a Git requirement is

- **WHEN** the test reads the identifiers
- **THEN** a mapping with `type: git` gives its `name`, else its `source`; a mapping with no `type` gives its `name` when it starts with `git+` or `git@`; a plain string entry gives the string when it starts with `git+` or `git@`

#### Scenario: A mixed requirements file

- **WHEN** the test gives `git_collection_names` a file with one `type: galaxy`, one `type: git` and one `type: file` requirement
- **THEN** it returns only the name of the `type: git` requirement

#### Scenario: A Git requirement with no name

- **WHEN** a `type: git` requirement holds a `source` and no `name`
- **THEN** `git_collection_names` returns the `source` as its identifier

#### Scenario: A Git requirement with no type

- **WHEN** the requirements file holds a mapping with no `type` and the `name` `git+https://example.com/org/priv.git`, and a plain string entry `git+https://example.com/org/other.git,main`
- **THEN** `git_collection_names` returns both identifiers

#### Scenario: An entry that is no Git requirement

- **WHEN** the requirements file holds a mapping with no `type` and a `source` that starts with `git+`, a mapping with `type: galaxy` and a `git+` name, and an entry that is a number
- **THEN** `git_collection_names` returns no name and raises no error

### Requirement: The infra-plan publish writes one result line

The `publish` phase of `devops roadmap step infra-plan`, and the one-run form that posts the same comment, SHALL write one `roadmap job result: job=infra_plan` JSON line to stderr for each comment that they post, with `playbook=<name>`. A phase that posts no comment and exits 0 SHALL write no line. An exception that stops a phase SHALL write a `result=failed` line.

#### Scenario: The publish phase reads a plan that failed

- **WHEN** `devops roadmap step infra-plan --repo example-org/infra --pull 1 --head main --playbook ansible/playbooks/03_k3s.yaml --phase publish --work <folder>` runs on a run folder whose `out/infra-plan.json` holds a plan with the status `failed`
- **THEN** the command exits 0, posts or updates the marked comment, and stderr holds one JSON line whose `message` starts `roadmap job result: job=infra_plan`, with `result=failed`, `success=false`, `class=infra_plan` and `playbook=ansible/playbooks/03_k3s.yaml`

#### Scenario: The publish phase posts the comment

- **WHEN** the same command runs on a run folder whose plan holds a change on a host
- **THEN** the command exits 0, and stderr holds one line with `result=planned`, `success=true`, `class=none` and `playbook=ansible/playbooks/03_k3s.yaml`

#### Scenario: The one-run form posts the comment

- **WHEN** `devops roadmap step infra-plan --repo example-org/infra --pull 1 --head main` runs with no `--phase` and posts or updates the comment
- **THEN** the command exits 0, and stderr holds one line `roadmap job result: job=infra_plan` with `result=planned` and `class=none`, or `result=failed` and `class=infra_plan`

#### Scenario: A phase that posts no comment

- **WHEN** the command runs with `--phase prepare`, with `--phase agent`, or with any phase for a repository whose `agent_access` is `none`, or with `--dry-run`
- **THEN** the command writes no `roadmap job result` line and exits 0

#### Scenario: An exception in prepare or agent

- **WHEN** the command runs with `--phase prepare` or with `--phase agent` and an exception stops the phase
- **THEN** stderr holds one line `roadmap job result: job=infra_plan` with `result=failed`, `success=false` and a non-empty `class=`, and the command exits non-zero

#### Scenario: The publish log of the next homelab Job after the release

- **WHEN** after the release an agent runs `kubectl -n devops get job <job> -o jsonpath='{.status.succeeded}'` and `kubectl -n devops logs <pod> -c publish` for the next `infra-plan` Job of dan-petty/homelab, or the Loki query `{namespace="devops"} |= "roadmap job result: job=infra_plan"` for the pod when the pod is gone
- **THEN** the Job has `status.succeeded` 1, and the log holds one line with `job=infra_plan repo=dan-petty/homelab`, with `success=true` when the plan passed or `success=false` with `class=infra_plan` when the plan failed

### Requirement: A publish failure to post names the class of its error

A `publish` phase that cannot post the comment and exits non-zero SHALL carry a non-empty `class=` on its result line: the class of the typed `DevOpsCLIError` that stopped the phase, as `failure_class_of` gives it, and `infra_plan_publish` when the failure has no typed class.

#### Scenario: A typed error of the publish phase

- **WHEN** `out/infra-plan.json` holds a plan of another repository and the publish phase runs
- **THEN** the command exits 1, prints the refusal on stdout, posts no comment, and its result line holds `result=failed`, `success=false` and `class=ci_infra`

#### Scenario: A publish phase that cannot post the comment with no typed error

- **WHEN** the publish phase cannot post the comment and the failure has no typed class
- **THEN** the command exits non-zero and its result line holds `result=failed`, `success=false`, `class=infra_plan_publish` and `infra=false`
