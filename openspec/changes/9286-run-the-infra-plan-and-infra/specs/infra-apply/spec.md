# Spec Delta

## ADDED Requirements

### Requirement: The infra-apply step takes a phase and a run folder

`devops roadmap step infra-apply` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and `--phase` SHALL have no value `all`. A phase with no `--work` SHALL exit 1. With no `--phase`, one process SHALL run the clone, the plan, the apply and the comment. The agent phase SHALL clear the dumpable flag of its process before it runs a playbook, and SHALL refuse to start when its environment holds the App private key, `GH_TOKEN` or `GITHUB_TOKEN`.

#### Scenario: Each container of an infra-apply runner Job accepts its args

- **WHEN** a test builds the Job of `infra_apply_unit` with `runner_job` from the phased CronJob, and parses the args of each container with click `make_context` and no `resilient_parsing`
- **THEN** `prepare`, `agent` and `publish` each parse with no `NoSuchOption`, and each gets its own `--phase`

#### Scenario: A phase needs a run folder

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit <sha> --phase prepare` runs with no `--work`
- **THEN** the command exits 1, names `--work`, and clones nothing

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
