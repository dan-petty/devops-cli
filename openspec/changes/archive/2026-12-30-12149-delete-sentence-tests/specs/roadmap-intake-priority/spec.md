# Spec Delta

## REMOVED Requirements

### Requirement: P0 evidence parity
**Reason**: One scenario asks only that an old phrase stays absent from a message. It finds no fault of intake. The evidence rules are behavior and stay.
**Migration**: The requirement `Evidence parity of a P0 proposal` holds the evidence rules and their three scenarios.

### Requirement: The prompt and page define the broad criteria
**Reason**: The requirement also asks for the text of `docs/roadmap/intake.md`, which no program reads, and its scenario asks for a test of the sentences of the prompt and of the page.
**Migration**: The requirement `The prompt defines the broad criteria` holds the three definitions of the prompt.

### Requirement: The prompt and page list four counterexamples
**Reason**: The requirement also asks for the text of `docs/roadmap/intake.md`, which no program reads, and its scenario asks for a test of the sentences of the prompt and of the page.
**Migration**: The requirement `The prompt lists four counterexamples` holds the four counterexamples of the prompt.

## ADDED Requirements

### Requirement: Evidence parity of a P0 proposal

On an agent-filed item, intake SHALL set a model `P0-Critical` with evidence that GitHub confirms to `P0-Critical`, and a model `P0-Critical` with no evidence to `P1-High`. Intake SHALL NOT lower confirmed evidence on an agent-filed item because its author has no write access. On an item that no agent filed, intake SHALL keep the write-access test for the author.

#### Scenario: Confirmed evidence and no evidence

- **WHEN** two agent-filed proposals both propose `P0-Critical`, one cites evidence that GitHub confirms and the other cites no evidence
- **THEN** the confirmed-evidence proposal gets `P0-Critical` and the no-evidence proposal gets `P1-High`

#### Scenario: Evidence is not in the text

- **WHEN** an agent-filed proposal of a model `P0-Critical` cites evidence that GitHub confirms but the value is not in the title or body
- **THEN** intake refuses the evidence and sets `P1-High`

#### Scenario: An outsider cites a real failed run

- **WHEN** an item with no `source/agent` label, from an author with no write access, with a model `P0-Critical`, cites a failed run of this repository that GitHub confirms and that is in the text
- **THEN** intake sets `P1-High` and the reason says that the author has no write access

### Requirement: The prompt defines the broad criteria

The intake system prompt SHALL define a CI failure as a required check failure on `main` or a pull request, slow CI as a required check that averages more than 6 minutes (the 5 minute limit and the 1 minute tolerance of `AGENTS.md`), and a service-job failure as a Service job or production CronJob that does not do its task, not an audit job that reports a finding.

#### Scenario: A slow check is a P0 fact

- **WHEN** a proposal holds a `ci_slow` fact whose quote is in the body
- **THEN** the fact passes and intake sets `P0-Critical`

#### Scenario: A manual check is not CI

- **WHEN** intake reads an issue that reports only the failure of a manual after-merge check
- **THEN** the model gives no `ci_fails` fact for the issue

### Requirement: The prompt lists four counterexamples

The intake system prompt SHALL list four counterexamples: a latent risk is not live, a feature that never worked is not a regression, an incident severity does not move to its fix item, and a working fallback is not a degradation.

#### Scenario: An issue that holds only a counterexample

- **WHEN** intake reads an issue that reports only a latent risk, a feature that never worked, the severity of an incident that the issue fixes, or a working fallback
- **THEN** the model gives no P0 fact and no P1 fact for the issue
