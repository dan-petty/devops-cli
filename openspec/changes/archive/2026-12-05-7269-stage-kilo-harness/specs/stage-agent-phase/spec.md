## ADDED Requirements

### Requirement: Stage engine adapter
The stage agent phase SHALL run the engine selected by `roadmap.stage.engine` behind the existing prepare, agent, and publish contract, writing `out/plan.patch`, `out/summary.json`, and `out/outcome.json` when using Kilo.

#### Scenario: Kilo engine writes the stage artifacts
- **WHEN** the stage agent phase runs with engine `kilo` and a fake `kilo` executable writes changes in the prepared clone and exits 0
- **THEN** the phase writes `out/plan.patch`, `out/summary.json`, and `out/outcome.json`

### Requirement: Engine selection setting
The stage job SHALL select its engine from `roadmap.stage.engine` (default `coder`) and `roadmap.stage.engine_share` (0 to 100, default 0).

#### Scenario: Default engine is Coder
- **WHEN** `roadmap.stage.engine` is unset and `roadmap.stage.engine_share` is `0`
- **THEN** the stage job runs the `coder` engine and logs `engine=coder`

### Requirement: Stable engine share
The engine selector SHALL deterministically return the same engine for the same item number, stage job name, and share.

#### Scenario: Same input returns the same engine
- **WHEN** the selector is called twice with the same item number, job name, and share
- **THEN** both calls return the same engine

### Requirement: Engine in the result line
The stage result line SHALL append `engine=<name>` after all existing fields including `version=`.

#### Scenario: Result line names Kilo
- **WHEN** the stage job completes an attempt with the `kilo` engine
- **THEN** the logged result line ends with `engine=kilo` and existing fields retain their positions

### Requirement: Kilo credential isolation
The Kilo engine SHALL run after `_refuse_credentials` with only the model key and SHALL refuse the GitHub App private key or any GitHub token in the environment.

#### Scenario: Kilo process environment refuses credentials
- **WHEN** the stage agent phase starts with engine `kilo` while a refused GitHub key or token variable is set
- **THEN** the phase raises `RoadmapStageError` and creates no output artifact

### Requirement: Kilo refuses a gh login
The Kilo engine SHALL refuse an active `gh` login before starting the Kilo CLI process.

#### Scenario: Kilo run with a gh login
- **WHEN** the stage agent phase starts with engine `kilo` while `gh` reports an active login
- **THEN** the phase raises `RoadmapStageError` from `_refuse_credentials` and creates no output artifact
