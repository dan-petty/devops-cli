# roadmap-alternatives/agent Specification

## Purpose
The request of one alternatives check: its item, its replies, the tools of the agent, the context window, and the job comments that it reads.

## Requirements

### Requirement: The agent finds facts with three tools only
The check of one item SHALL be one agent run with the tools `search_web`, `github_repository` and `deps_dev_package`. `search_web` SHALL run at most `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches of 5 results each, and the two fact tools SHALL make at most `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` reads together. A tool SHALL answer a failed read, or a read over its limit, as text. `pypi_package` MUST NOT exist, and no module of the roadmap package SHALL hold `pypi.org/pypi`.

#### Scenario: The search limit
- **WHEN** the model calls the web search tool four times for one item
- **THEN** three calls search and the fourth answers that the limit is reached

#### Scenario: CARGO and PYPI package facts
- **WHEN** `deps_dev_package` reads the package record of a package for its default version, and then the version record of that version, for the pair CARGO and serde and for the pair PYPI and httpx; the test calls `deps_dev_package` for the pair CARGO and serde and for the pair PYPI and httpx, with recorded deps.dev answers for the package and the version endpoints
- **THEN** the tool returns the latest version, the license and the publish date of each package

#### Scenario: A PyPI package that states its license in a field other than the SPDX expression
- **WHEN** the model calls `deps_dev_package` for the pair PYPI and httpx, and the version record of the default version holds the license MIT
- **THEN** the answer gives MIT as the license, and it says that the license is not stated when the version record holds no license entry

#### Scenario: A repository with no release
- **WHEN** the model calls the repository tool for a repository that has no release
- **THEN** the answer gives the license, the last push and the star count, and says that the repository has no release

#### Scenario: No PyPI JSON path remains
- **WHEN** the test runs the command `git grep -n pypi.org/pypi src/devops_cli/roadmap`
- **THEN** the command returns no line

### Requirement: The request holds the item and the replies
The request to the model SHALL hold the item's title, its body without the record block and without the job's block, and the budget. It SHALL also hold the comments of trusted authors after the job's last comment, or every comment of trusted authors when the job left none. A trusted author is a person with write access or the Service App's bot (`roadmap-author-trust`). A comment of any other account SHALL NOT reach the model. The prompt SHALL name the package systems of the repository.

#### Scenario: A request
- **WHEN** an item with a body, a job block and two comments after the job's last comment is checked
- **THEN** the request holds the title, the body without the block, the two comments in `replies`, and the budget of `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches and `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` fact reads

#### Scenario: A comment of an account that the jobs do not trust
- **WHEN** an account with the association NONE, `dependabot[bot]` and the owner comment on an item, and the first account also writes the marker of the job
- **THEN** the `replies` of the request hold the comment of the owner only

#### Scenario: Rust profile prompt
- **WHEN** the package systems come from the project profile of the clone, and the test renders the prompt with `alternatives_prompt` for a repository whose project profile holds CARGO
- **THEN** the prompt names CARGO and does not name PYPI

#### Scenario: A run with no clone
- **WHEN** the package systems come from the purl type of each package of the inventory, and the test calls `package_systems_of` with no clone and an inventory built by `read_inventory` from a store seeded with the purl `pkg:cargo/serde@1.0.0`
- **THEN** the systems hold CARGO and no PYPI

### Requirement: The check reads the context window of the alternatives task
The run of one item SHALL pass the context window of the `alternatives` task to the investigation, so that the window ends the tools of the run before the counts do.

#### Scenario: The window reaches the run
- **WHEN** an item is checked and the window of the `alternatives` task is 65536 tokens
- **THEN** the investigation gets the window 65536

### Requirement: Job comments in alternatives request
The alternatives request SHALL keep comments of other roadmap jobs in a separate `job_comments` list, labeled with the name of each job. It SHALL NOT put job comments in `replies`.

#### Scenario: An intake reason reaches the request
- **WHEN** the item has an intake reason comment and the alternatives request is built
- **THEN** the request holds the comment in `job_comments` with job `intake`.

#### Scenario: A person reply and a job comment on one item
- **WHEN** the item has one person reply and one intake reason comment
- **THEN** the `replies` list holds only the person reply and the `job_comments` list holds only the intake reason comment.

### Requirement: Comment window for alternatives
The alternatives request SHALL show the newest comments whole and SHALL give one index line for each older comment.

#### Scenario: Comments exceed token room
- **WHEN** the comments of the item exceed the token room of the alternatives request
- **THEN** the newest comment is whole and each older comment has an index line

### Requirement: Prepare writes the agent input to the shared volume
The prepare phase SHALL read the item with the token of its job row and SHALL write `state/state.json` and, for non-skip items, `work/input.json` to the shared `emptyDir`.

#### Scenario: One alternatives item in the prepare phase
- **WHEN** `prepare_alternatives` runs over one non-skip alternatives item with the shared `emptyDir` set
- **THEN** it writes `work/input.json` holding the item number, title, and request text and writes `state/state.json`

### Requirement: Agent phase refuses an App key or a GitHub token
The alternatives agent phase SHALL stop before its model call with a typed error naming the variable when `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `GH_TOKEN`, or `GITHUB_TOKEN` is set in its environment.

#### Scenario: The App key and a GitHub token in the agent environment
- **WHEN** `agent_alternatives` runs with `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `GH_TOKEN` set
- **THEN** it raises `RoadmapAlternativesError` naming both variables before any model call

### Requirement: Agent phase writes the typed result to the shared volume
The alternatives agent phase SHALL run with no GitHub store, make no GitHub request, and write its typed `AlternativesReply` result to `out/result.json` in the shared `emptyDir`.

#### Scenario: One alternatives reply from the agent phase
- **WHEN** `agent_alternatives` runs over `work/input.json` with a scripted `AlternativesReply`
- **THEN** it writes `out/result.json` holding that reply and makes no GitHub request

### Requirement: Publish validates the typed result and enforces caps
The publish phase MUST validate `out/result.json` as data against `AlternativesReply` before any write, MUST refuse proposals targeting another item or an undeclared write kind, and SHALL cap each declared write kind while logging one line naming `kind`, `cap`, and `count`.

#### Scenario: Invalid result, cross-item proposal, undeclared kind, and cap exceeded
- **WHEN** `publish_alternatives` reads an invalid result file, or `CappedAlternativesPublisher` receives a cross-item comment, an undeclared kind, or one comment over its cap
- **THEN** invalid results raise `PhaseOutputError` with zero GitHub writes, cross-item and undeclared proposals are refused, and capped kinds apply up to the cap and log `kind`, `cap`, and `count`

### Requirement: Admission policy enforces credential-free agent containers on roadmap WorkflowTemplates
ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL refuse any `roadmap-*` WorkflowTemplate in namespace `devops` whose container `agent` or `judge` in `initContainers`, `container` or `containerSet.containers` uses `envFrom` or reads any Secret key other than `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (`api-key`).

#### Scenario: Validating roadmap WorkflowTemplates at admission
- **WHEN** `roadmap-service-jobs` evaluates `roadmap-alternatives`, `roadmap-refine`, `roadmap-resolve` and `roadmap-stage` and a `roadmap-*` WorkflowTemplate whose container `agent` or `judge` reads `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` or sets `envFrom` in each of the `initContainers` and `containerSet.containers` shapes
- **THEN** the four `roadmap-*` WorkflowTemplates are admitted and each violating template is refused

#### Scenario: Validate the admission policy
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on the changed `k8s/devops/roadmap-service/admissionpolicy.yaml`
- **THEN** the command exits 0 and validates the policy with the `containerSet` rule

### Requirement: The alternatives check offers no comment read tool
The alternatives check SHALL offer no tool that reads a comment of the item. The tools of its run SHALL NOT hold `read_comment`, and the request SHALL NOT hold a `note` key.

#### Scenario: Older job comments are index lines
- **WHEN** the job comments of the item exceed the token room of the alternatives request, so that the older ones are index lines
- **THEN** the request has no `note` key and the tools of the run hold no `read_comment`

#### Scenario: The other tools of the run
- **WHEN** the tools of an alternatives run are listed
- **THEN** the names hold `search_web`, `deps_dev_package` and `read_adr`, and `github_repository` when the run has a store

### Requirement: The temporary folder of prepare holds the clone
The volume at `/tmp` of phase `prepare` of WorkflowTemplate `roadmap-alternatives` SHALL have a size limit of 1Gi, so that it holds the shallow clone of each repository of the Service.

#### Scenario: The size limit in the rendered manifests
- **WHEN** `kubectl kustomize k8s/devops | yq 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-alternatives") | .spec.templates[].volumes[] | select(.name == "prepare-tmp") | .emptyDir.sizeLimit'` runs
- **THEN** it prints `1Gi`
