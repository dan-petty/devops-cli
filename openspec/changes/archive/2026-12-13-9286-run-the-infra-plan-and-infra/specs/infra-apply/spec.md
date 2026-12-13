# Spec Delta

## MODIFIED Requirements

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
- **WHEN** `devops roadmap step infra-apply --phase prepare` and then `--phase agent` run on one `--work` folder
- **THEN** `prepare` fetches `origin` and writes the hold to `work/infra-state.json`, and `agent` starts no `git fetch` and applies the commit that `prepare` wrote

#### Scenario: The one-run form checks the hold itself
- **WHEN** `devops roadmap step infra-apply` runs with no `--phase`, or `devops infra apply` runs
- **THEN** `apply_saved_plan` fetches `origin` and checks the hold as before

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

### Requirement: Emit one infra_apply result line per apply
Each `devops infra apply` run SHALL log one `RoadmapJob.INFRA_APPLY` result line via `log_job_result` with `applied` for `ApplyResult.OK` or `failed` for `REFUSED`/`STOPPED`, carrying `repo`, `item` (pull request number when run from `roadmap step infra-apply`, else `None`), `playbook`, `hosts`, `changed`, `retries`, and no host name or address (#8500). In the phased form, the `publish` phase SHALL log the line once, and the `agent` phase SHALL log none.

#### Scenario: Apply ends ok or stops
- **WHEN** `apply_saved_plan` finishes `ok` or stops/refuses in the CLI form or in the one-run form
- **THEN** `log_job_result` receives one `INFRA_APPLY` call with `applied` or `failed`, `playbook`, `hosts`, `changed`, and `retries`

#### Scenario: The phased form logs the line in publish
- **WHEN** the three phases run on one `--work` folder
- **THEN** the `agent` phase makes no `log_job_result` call, and the `publish` phase makes one `INFRA_APPLY` call with the same fields

## ADDED Requirements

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

- **WHEN** `devops roadmap step infra-apply --phase agent` starts with `GH_TOKEN` in its environment
- **THEN** the command exits 1, names `GH_TOKEN`, and runs no playbook

### Requirement: The infra-apply prepare phase clones the commit

`prepare` SHALL clone the infra repository at the ref or commit that `--commit` names, which may be a branch, a pull request head or a commit SHA, into `work/infra` of the run folder with the App key. It SHALL refuse a commit that `origin` does not hold, write the commit and the origin hold to `work/infra-state.json`, and run no playbook.

#### Scenario: The prepare phase refuses a commit that origin does not hold

- **WHEN** `--commit` names a commit that no ref of `origin` holds, and `devops roadmap step infra-apply --phase prepare --work <folder>` runs
- **THEN** the command exits 1, names the commit, and starts no `ansible-runner`

### Requirement: The infra-apply agent and publish phases apply the plan and write the line

The agent phase SHALL plan and apply the plan on the clone of `prepare` with the SSH key and no GitHub request, and SHALL write the plan, the commit that it read, the apply report and its counts to `out/infra-apply.json`. `publish` SHALL read them as data with a size limit, post or update the marked comment, create or update the failure issue as one run does, and write the `infra_apply` result line.


#### Scenario: The three phases give the result of one run

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit main` runs with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder, with doubled outputs of git, Ansible and `kubectl`
- **THEN** each phase exits 0, `prepare` starts only the clone and the fetch, `publish` posts the comment and the result line of one run with no `--phase`, and the agent phase sends no GitHub request and clears the dumpable flag of its process

#### Scenario: Publish writes the infra_apply result line

- **WHEN** the `publish` phase writes the `infra_apply` line of an apply report and a test applies `RESULT_LINE_SELECTOR` to that line
- **THEN** the selector matches the line, whose `container` is `publish` and whose `job` is `infra_apply`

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
