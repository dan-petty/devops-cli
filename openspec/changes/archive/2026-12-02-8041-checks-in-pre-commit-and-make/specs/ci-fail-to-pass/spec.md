## ADDED Requirements

### Requirement: The check runs only for a fix that changes the code under src
The workflow `Fail-to-Pass Test Replay` SHALL run for a pull request that changes a `.py` file under `src/` outside the knowledge base, and its job SHALL run only for a fix title. A change of a path under `tests/gate/` starts nothing, because the directory no longer exists.

#### Scenario: A change of source code
- **WHEN** a pull request with a fix title changes a `.py` file under `src/devops_cli/`
- **THEN** the job runs

### Requirement: A fix that changes no source code needs no failing proof
`devops ci fail-to-pass` SHALL pass with no replay when the fix changes no source code.

#### Scenario: A fix of documents
- **WHEN** a fix changes only documents
- **THEN** the command exits 0 and names no replay

## MODIFIED Requirements

### Requirement: A changed support file takes the base version
The replay SHALL write the base version of each changed file under `tests/` that is neither a `tests/**/test_*.py` module, when the base holds that path.

#### Scenario: Changed support module and tests conftest
- **WHEN** the changed files hold `src/devops_cli/ci/fail_to_pass.py`, `tests/support/base_replay.py`, and `tests/conftest.py`, and the base holds both `tests/` paths
- **THEN** the base worktree holds the base versions of `tests/support/base_replay.py` and `tests/conftest.py` when pytest starts

### Requirement: The contributing guide states the base support file rule
`CONTRIBUTING.md` SHALL state that the replay writes the base version of each changed support file under `tests/` (such as `tests/conftest.py` or `tests/support/` modules) while keeping the head version of changed test modules, and that a new helper imported on base belongs in a new support file or the changed test file.

#### Scenario: Contributing guide documents base support replay
- **WHEN** the fail-to-pass section of `CONTRIBUTING.md` is read
- **THEN** it states that changed `tests/conftest.py` and `tests/support/` modules replay at their base version and new helpers go in a new file or the changed test file

## REMOVED Requirements

### Requirement: The check runs only for a fix that changes the code under src or a gate check
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A changed gate check is replayed with its row
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A gate case that fails on base and passes on head proves the fix
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A base failure of an unchanged check module refuses the replay
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A gate row that cannot run refuses the replay
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The dry run lists the gate row runs
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Each gate row run imports the source of its tree
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A gate check module that only loses checks needs no proof
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A left-out statement runs no code at import
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A deleted gate check module names its checks
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: The dry run lists the reads of a changed gate check module
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A fix that changes no source code and no gate module needs no failing proof
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A changed module directly under tests/gate is replayed with its row
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: One problem per line
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: A base-only problem line proves the fix
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: No base problem refuses the replay
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Empty gate module detection
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Shared gate runner harness in Fail-to-Pass
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".

### Requirement: Changed test, gate check, added support, and deleted support files keep expected versions
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".
