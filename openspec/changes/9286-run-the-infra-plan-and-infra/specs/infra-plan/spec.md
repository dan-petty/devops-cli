# Spec Delta

## ADDED Requirements

### Requirement: The infra-plan step takes a phase and a run folder

`devops roadmap step infra-plan` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and `--phase` SHALL have no value `all`. A phase with no `--work` SHALL exit 1. With no `--phase`, one process SHALL run the clone, the plan and the comment. The agent phase SHALL clear the dumpable flag of its process before it runs a playbook, and SHALL refuse to start when its environment holds the App private key, `GH_TOKEN` or `GITHUB_TOKEN`.

#### Scenario: Each container of an infra-plan runner Job accepts its args

- **WHEN** a test builds the Job of `infra_plan_unit` with `runner_job` from the phased CronJob, and parses the args of each container with click `make_context` and no `resilient_parsing`
- **THEN** `prepare`, `agent` and `publish` each parse with no `NoSuchOption`, and each gets its own `--phase`

#### Scenario: A phase needs a run folder

- **WHEN** `devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase prepare` runs with no `--work`
- **THEN** the command exits 1, names `--work`, and clones nothing

#### Scenario: The agent phase refuses a GitHub token

- **WHEN** `devops roadmap step infra-plan --phase agent` starts with `GH_TOKEN` in its environment
- **THEN** the command exits 1, names `GH_TOKEN`, and runs no playbook

### Requirement: The infra-plan prepare phase clones the ref

`prepare` SHALL clone the infra repository at the ref or commit that `--head` names, which may be a branch, a pull request head or a commit SHA, into `work/infra` of the run folder with the App key, and SHALL write the ref and the commit to `work/infra-state.json`. It SHALL run no playbook.

#### Scenario: The prepare phase clones a commit SHA

- **WHEN** `--head` names a commit SHA that `origin` holds, and `devops roadmap step infra-plan --phase prepare --work <folder>` runs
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
