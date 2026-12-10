## ADDED Requirements

### Requirement: The docs-audit step takes a phase and a run folder
`devops roadmap step docs-audit` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and `--phase` SHALL have no value `all`. A phase with no `--work` SHALL exit 1. With no `--phase`, one process SHALL run the clone, the checks and the reconcile. The agent phase SHALL clear the dumpable flag of its process before it runs a check, and SHALL refuse to start when its environment holds the App private key, `GH_TOKEN` or `GITHUB_TOKEN`.

#### Scenario: Each container of a docs-audit runner Job accepts its args
- **WHEN** a test builds the Job of `docs_audit_unit` with `runner_job` from the phased CronJob, and parses the args of each container with click `make_context` and no `resilient_parsing`
- **THEN** `prepare`, `agent` and `publish` each parse with no `NoSuchOption`, and each gets its own `--phase`

#### Scenario: A phase needs a run folder
- **WHEN** `devops roadmap step docs-audit --repo example/project --phase prepare` runs with no `--work`
- **THEN** the command exits 1, names `--work`, and clones nothing

#### Scenario: The agent phase refuses a GitHub token
- **WHEN** `devops roadmap step docs-audit --phase agent` starts with `GH_TOKEN` in its environment
- **THEN** the command exits 1, names `GH_TOKEN`, and runs no check

### Requirement: The docs-audit phases split the clone, the checks and the reconcile
`prepare` SHALL clone the repository into `work/` of the run folder and run no code of the clone. The agent phase SHALL run the checks on that clone, write the finding groups to `out/groups.json` and make no GitHub request. `publish` SHALL read the groups as data with a size limit, refuse a group that is not a docs-audit group of the repository, reconcile the finding issues as one run does, and write no file of the run folder. In mode `off`, no phase SHALL clone, check or send a request.

#### Scenario: The three phases give the result of one run
- **WHEN** `devops roadmap step docs-audit --repo example/project` runs with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder, with doubled outputs of git and `rumdl`
- **THEN** each phase exits 0, `prepare` starts only `git clone`, `publish` prints the groups and the result line of one run with no `--phase`, the agent phase sends no GitHub request and clears the dumpable flag of its process, and the files of the run folder and their SHA-256 after `publish` are those after the agent phase

#### Scenario: Publish refuses groups that are not docs-audit groups of the repository
- **WHEN** `out/groups.json` holds a group of another repository, of another job, of an unknown kind, or with an unknown key
- **THEN** `publish_docs_audit` raises `PhaseOutputError` that names the file, and sends no GitHub request

#### Scenario: Publish reads the groups of a large repository
- **WHEN** `out/groups.json` holds more than 2 MiB of docs-audit groups of the repository
- **THEN** `publish_docs_audit` reads the file, which is below its limit of 16 MiB, and plans each of its groups

#### Scenario: The phases in mode off
- **WHEN** `prepare_docs_audit`, `collect_docs_audit` and `publish_docs_audit` run in mode `off`
- **THEN** no program starts, no GitHub request is sent, and `publish_docs_audit` gives the result of one run in mode `off`
