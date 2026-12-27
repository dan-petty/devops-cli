# roadmap-intake-priority Specification

## Purpose

How intake derives an item priority from urgency facts that code checks, so a broad or wrong fact does not set P0 or P1, and confirmed evidence never lowers a priority.

## Requirements

### Requirement: Priority from checked facts

The intake priority SHALL be the highest of the passing P0 fact, the evidence that GitHub confirms (`P0-Critical`) and the passing P1 fact, so a fact that adds support never lowers it. When no fact passes and no evidence is confirmed, intake SHALL keep the model's `P2-Medium` or `P3-Low`, SHALL set a model `P1-High` to `P2-Medium`, and SHALL cap a model `P0-Critical` at `P1-High` unless GitHub confirms its evidence.

#### Scenario: A P0 fact and a P1 fact pass

- **WHEN** a proposal holds a P0 fact and a P1 fact, and both quotes are in the title or body
- **THEN** intake sets `P0-Critical`

#### Scenario: A P1 fact passes and the evidence is confirmed

- **WHEN** an agent-filed proposal holds a P1 fact whose quote is in the body and cites evidence that GitHub confirms
- **THEN** intake sets `P0-Critical`, the same as for the evidence alone

#### Scenario: No fact passes and the model proposes P2

- **WHEN** no fact passes and the model proposes `P2-Medium`
- **THEN** intake sets `P2-Medium`

#### Scenario: No fact passes and the model proposes P1

- **WHEN** no fact passes and the model proposes `P1-High`
- **THEN** intake sets `P2-Medium`

#### Scenario: No fact passes and the model proposes P0

- **WHEN** no fact passes and the model proposes `P0-Critical` with no confirmed evidence
- **THEN** intake sets `P1-High` and records the cap reason

### Requirement: A fact names a criterion and quotes the text

Intake SHALL accept an urgency fact only when its quote is a substring of the candidate title or body. The reply schema already limits the criterion of a fact to the written P0 and P1 keys, so code does not check the criterion again. Intake SHALL record each refused fact with its refusal reason.

#### Scenario: A quote is absent from the body

- **WHEN** an agent-filed proposal holds a P0 fact with a quote that is not in the title or body and a P1 fact with a quote that is in the body
- **THEN** intake refuses the P0 fact, records the refusal, and sets the priority to `P1-High`

#### Scenario: A quote is in the body

- **WHEN** a P0 fact quotes a sentence of the body
- **THEN** intake accepts the fact

### Requirement: A blocker fact needs the blocked issue priority

Intake SHALL accept a blocker fact only when the candidate names an issue that it blocks under a Dependencies heading and the priority label of that issue is the same as or higher than the fact's criterion. An issue that blocks the candidate SHALL NOT count as a blocked issue. Otherwise intake SHALL refuse the fact.

#### Scenario: A P1 blocker fact names a P2 issue

- **WHEN** a P1 blocker fact names #5161 with `This item blocks #5161.` under a Dependencies heading, and GitHub shows #5161 at `P2-Medium`
- **THEN** intake refuses the blocker fact and sets `P2-Medium` when no other fact passes

#### Scenario: A P1 blocker fact names a P1 issue

- **WHEN** a P1 blocker fact names #5161 with `This item blocks #5161.` under a Dependencies heading, and GitHub shows #5161 at `P1-High`
- **THEN** intake accepts the blocker fact and sets `P1-High`

#### Scenario: The candidate depends on a P1 issue

- **WHEN** a P1 blocker fact names #5161 with `Depends on #5161.` under a Dependencies heading, and GitHub shows #5161 at `P1-High`
- **THEN** intake refuses the blocker fact and sets `P2-Medium` when no other fact passes

#### Scenario: A blocker fact names no issue under a Dependencies heading

- **WHEN** a blocker fact names an issue that the body does not list under a Dependencies heading
- **THEN** intake refuses the blocker fact

### Requirement: P0 evidence parity

On an agent-filed item, intake SHALL set a model `P0-Critical` with evidence that GitHub confirms to `P0-Critical`, and a model `P0-Critical` with no evidence to `P1-High`. Intake SHALL NOT lower confirmed evidence on an agent-filed item because its author has no write access. On an item that no agent filed, intake SHALL keep the write-access test for the author, and the reason text for a granted P0 SHALL NOT say that the source is trusted when the item is agent-filed.

#### Scenario: Confirmed evidence and no evidence

- **WHEN** two agent-filed proposals both propose `P0-Critical`, one cites evidence that GitHub confirms and the other cites no evidence
- **THEN** the confirmed-evidence proposal gets `P0-Critical` and the no-evidence proposal gets `P1-High`

#### Scenario: Evidence is not in the text

- **WHEN** an agent-filed proposal of a model `P0-Critical` cites evidence that GitHub confirms but the value is not in the title or body
- **THEN** intake refuses the evidence and sets `P1-High`

#### Scenario: An outsider cites a real failed run

- **WHEN** an item with no `source/agent` label, from an author with no write access, with a model `P0-Critical`, cites a failed run of this repository that GitHub confirms and that is in the text
- **THEN** intake sets `P1-High` and the reason says that the author has no write access

#### Scenario: The granted reason of an agent-filed item

- **WHEN** a test reads the text of the granted-P0 message
- **THEN** the text holds no `trusted source`

### Requirement: The prompt and page define the broad criteria

The intake system prompt and `docs/roadmap/intake.md` SHALL define a CI failure as a required check failure on `main` or a pull request, slow CI as a required check that averages more than 6 minutes (the 5 minute limit and the 1 minute tolerance of `AGENTS.md`), and a service-job failure as a Service job or production CronJob that does not do its task, not an audit job that reports a finding.

#### Scenario: Read the prompt and the page

- **WHEN** a test reads the intake system prompt and the intake page
- **THEN** both hold the required-check definition, the slow-check definition and the production-job definition

#### Scenario: A slow check is a P0 fact

- **WHEN** a proposal holds a `ci_slow` fact whose quote is in the body
- **THEN** the fact passes and intake sets `P0-Critical`

#### Scenario: A manual check is not CI

- **WHEN** a test reads the intake system prompt and the intake page
- **THEN** both say that a manual after-merge check is not a CI failure

### Requirement: The prompt and page list four counterexamples

The intake system prompt and `docs/roadmap/intake.md` SHALL list four counterexamples: a latent risk is not live, a feature that never worked is not a regression, an incident severity does not move to its fix item, and a working fallback is not a degradation.

#### Scenario: Read the four counterexamples

- **WHEN** a test reads the intake system prompt and the intake page
- **THEN** both hold the latent-risk, never-worked, incident-severity and working-fallback counterexamples

### Requirement: The priority regression fixture

The package SHALL hold `src/devops_cli/roadmap/intake_priority_cases.json` with 17 cases in the form of an agent-filed item: 13 issues of `dan-petty/devops-cli` and 4 invented cases of `example/platform`. Each case SHALL hold the repository, number, title, full body, model priority, model facts, model evidence (one evidence object or null), recorded priority, corrected priority, blocked priorities and confirmed evidence.

#### Scenario: Load the priority fixture

- **WHEN** a unit test loads the file with a Pydantic model that sets `extra="forbid"`
- **THEN** 17 cases load, and each case holds the repository, number, title, body, model priority, model facts, model evidence, recorded priority, corrected priority, blocked priorities and confirmed evidence

#### Scenario: Read the evidence cases

- **WHEN** a test reads the cases `dan-petty/devops-cli#9486` and `example/platform#104`
- **THEN** each case holds a `model_evidence` object that is in the confirmed evidence of the case, and the other 15 cases hold `model_evidence` null

### Requirement: The fixture states what its cases are

The `about` text of the fixture SHALL say that the 13 cases of `dan-petty/devops-cli` are agent-filed items, open or closed. It SHALL say that their corrected priority is the priority after an agent check. It SHALL say that the 4 cases of `example/platform` are invented, and what their recorded priority and their corrected priority mean.

#### Scenario: Read the about text

- **WHEN** a test reads the `about` text of the file
- **THEN** it says that the 13 cases of `dan-petty/devops-cli` are agent-filed items, open or closed, that the corrected priority is the priority after an agent check, and that the 4 cases of `example/platform` are invented

### Requirement: The devops-cli cases hold the text as filed

The title and body of each `dan-petty/devops-cli` case SHALL be the text that intake saw, the oldest version of that issue. No body of the fixture SHALL hold a job-record block. Each model fact quote SHALL be a substring of the title or body of its case.

#### Scenario: Read the case text

- **WHEN** a test reads the title and body of each case
- **THEN** no body holds a job-record block, and each model fact quote is a substring of the title or body

### Requirement: The fixture holds no private data

The priority regression fixture SHALL hold no data of rule 10 of `AGENTS.md` (an internal hostname, a private address, a device path or a secret).

#### Scenario: Scan the case text

- **WHEN** a test reads the body of each case
- **THEN** no body holds a private address or an address outside RFC 5737

### Requirement: The priority evaluation command

`devops roadmap eval intake --priority` SHALL run each case through intake with a seeded roadmap that answers the GitHub reads from the case facts, and SHALL send no GitHub request. It SHALL print one line for each case with the case name, recorded priority, corrected priority and run priority, then the count of run priorities that equal the corrected priority.

#### Scenario: Run the priority evaluation offline

- **WHEN** a test runs `devops roadmap eval intake --priority` with a stub model that returns each case's model priority and model facts
- **THEN** the command prints one line for each of the 17 cases, prints the count of run priorities that equal the corrected priority, and sends no GitHub request

### Requirement: The priority evaluation dry run and exit code

`devops roadmap eval intake --priority --dry-run` SHALL make no model call and no request, and SHALL list each case with the one `intake` call that a run makes for it. `devops roadmap eval intake --priority` SHALL exit 1 when the pass bar fails or when the model call of a case fails.

#### Scenario: Dry run of the priority evaluation

- **WHEN** a user runs `devops roadmap eval intake --priority --dry-run`
- **THEN** the command makes no model call and no request, prints one line for each of the 17 cases with its one `intake` call, and exits 0

#### Scenario: The pass bar fails

- **WHEN** a stub model leaves fewer than 13 cases at the corrected priority
- **THEN** the command prints the report and exits 1

#### Scenario: A model call fails

- **WHEN** the model call of one case raises
- **THEN** the report names that case as failed and the command exits 1

### Requirement: The priority evaluation pass bar

The priority evaluation SHALL report at least 13 of the 17 cases at the corrected priority and SHALL report `P0-Critical` for #9468, #9478 and #9502.

#### Scenario: Score the priority evaluation

- **WHEN** the priority evaluation runs on the 17 cases
- **THEN** the summary reports at least 13 of 17 matches and `P0-Critical` for #9468, #9478 and #9502

### Requirement: A reader can check each case

Each case of the priority regression fixture SHALL be an issue of the public repository `dan-petty/devops-cli` or an invented case. An invented case SHALL have the repository `example/platform` and a text that comes from no real item. Its recorded priority SHALL be the wrong priority that the case guards against, and its corrected priority SHALL be the priority that the criteria give.

#### Scenario: Read the repository of each case

- **WHEN** a test reads the repository of each case
- **THEN** it is `dan-petty/devops-cli` for 13 cases and `example/platform` for 4 cases
