## RENAMED Requirements

- FROM: `### Requirement: The fixture holds the text as filed`
- TO: `### Requirement: The devops-cli cases hold the text as filed`

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: A reader can check each case

Each case of the priority regression fixture SHALL be an issue of the public repository `dan-petty/devops-cli` or an invented case. An invented case SHALL have the repository `example/platform` and a text that comes from no real item. Its recorded priority SHALL be the wrong priority that the case guards against, and its corrected priority SHALL be the priority that the criteria give.

#### Scenario: Read the repository of each case

- **WHEN** a test reads the repository of each case
- **THEN** it is `dan-petty/devops-cli` for 13 cases and `example/platform` for 4 cases
