## MODIFIED Requirements

### Requirement: The infra-apply agent and publish phases apply the plan and write the line

The agent phase SHALL plan and apply the plan on the clone of `prepare` with the SSH key and no GitHub request, and SHALL write the plan, the commit that it read, the apply report and its counts to `out/infra-apply.json`. When `apply_saved_plan` refuses or stops during an apply, the agent phase SHALL still write that `ApplyReport` to `out/infra-apply.json` and exit 0 so `publish` runs. `publish` SHALL read them as data with a size limit, post or update the marked comment, write the audit record, metric and `infra_apply` result line, create or update the failure issue as one run does, and exit 1 on a refused or stopped report.

#### Scenario: The three phases give the result of one run

- **WHEN** `devops roadmap step infra-apply --repo example/infra --pull 1 --commit main` runs with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder, with doubled outputs of git, Ansible and `kubectl`
- **THEN** each phase exits 0, `prepare` starts only the clone and the fetch, `publish` posts the comment and the result line of one run with no `--phase`, and the agent phase sends no GitHub request and clears the dumpable flag of its process

#### Scenario: A refused or stopped apply is recorded by publish

- **WHEN** `apply_saved_plan` refuses in `check_plan` or raises mid-change during the `agent` phase
- **THEN** `agent` writes the `REFUSED` or `STOPPED` report to `out/infra-apply.json` and exits 0, and `publish` posts the comment, writes the audit record and `infra_apply` result line, opens the failure issue, and exits 1

#### Scenario: Publish writes the infra_apply result line

- **WHEN** the `publish` phase writes the `infra_apply` line of an apply report and a test applies `RESULT_LINE_SELECTOR` to that line
- **THEN** the selector matches the line, whose `container` is `publish` and whose `job` is `infra_apply`

#### Scenario: Publish refuses an apply report of another repository

- **WHEN** `out/infra-apply.json` holds a plan or report of another repository or an unknown key
- **THEN** `publish_infra_apply` raises `PhaseOutputError` that names the file, and posts no comment

#### Scenario: The agent phase needs the SSH key

- **WHEN** the agent phase starts and no file of `ssh.key_dir` or `ANSIBLE_SSH_PRIVATE_KEY_FILE` is a key of the infra repo prefix
- **THEN** the command exits 1, names the folder and Secret `devops/infra-ssh-key`, and runs no playbook
