## MODIFIED Requirements

### Requirement: The job runs steps only in a runner
The job SHALL run its agent only when `roadmap.implement.in_runner` is true. With it false, `--confirm` SHALL start a runner Job for the Item that `--item` names, or refuse before it reads a repository, writes to git or to GitHub, or calls a model, and name the supported command. Each confirmed phase entry SHALL raise `RoadmapImplementError` that names the setting when `roadmap.implement.in_runner` is false. `--plan` and `--dry-run` SHALL run the agent in no case.

#### Scenario: A workstation or the Service pod
- **WHEN** `devops roadmap implement --confirm` runs with `roadmap.implement.in_runner` false and no `--item`
- **THEN** the command exits 1, the message names `roadmap.implement.in_runner` and `devops k8s run-job --template runner` *(example)*, the model is not asked, and no git command, no GitHub request and no cluster request runs

#### Scenario: Confirmed phase outside a runner
- **WHEN** a confirmed phase runs with `roadmap.implement.in_runner` false
- **THEN** `require_runner` or `require_agent_runner` raises `RoadmapImplementError` that names `roadmap.implement.in_runner`, and the model is not asked

### Requirement: A runner process cannot be read by its own shell
Before it starts an agent, each phase in a runner SHALL clear the dumpable flag of its own process with `prctl(PR_SET_DUMPABLE, 0)`, so that no child reads `/proc/<pid>/environ` of the job. A call that the kernel refuses SHALL raise `RoadmapImplementError`, and no agent SHALL run. The shell of the agent SHALL get none of the variables of the job, except the cache folder of `uv`, `PYTEST_XDIST_AUTO_NUM_WORKERS` and the PATH.

#### Scenario: A child reads the environment of its parent
- **WHEN** a process sets the flag, holds a variable in its starting environment, and starts a child that opens `/proc/<parent pid>/environ`
- **THEN** the child gets `PermissionError`

#### Scenario: The refusal
- **WHEN** `prctl` returns -1 before a phase runs
- **THEN** `deny_environment_reads` raises `RoadmapImplementError` that names `PR_SET_DUMPABLE`, and no model request and no program runs

### Requirement: The job runs no step without a token for its repository
Before any step, `prepare` and `publish` SHALL raise `RoadmapImplementError` unless the process acts as the GitHub App and `service.github_app.token_repository` equals the repository of the plan. The message SHALL name the setting. A Job made by `devops k8s run-job` SHALL get that setting from `--repo`, and `run-job` SHALL refuse the runner template without `--repo`.

#### Scenario: A token for every repository
- **WHEN** `service.github_app.token_repository` is empty or names another repository
- **THEN** `require_runner` raises `RoadmapImplementError` that names the setting, the model is not asked, and no git command and no GitHub request runs

#### Scenario: A process that is not the App
- **WHEN** the process does not hold the private key of the GitHub App
- **THEN** `require_runner` raises `RoadmapImplementError` before any step

#### Scenario: run-job
- **WHEN** `devops k8s run-job --template runner -- roadmap implement --item 7` runs with no `--repo`
- **THEN** the command exits 1, names `--repo`, and sends no request
