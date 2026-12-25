# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: The stop clear module text names two rules`
- TO: `### Requirement: The stop clear module text names three rules`

## MODIFIED Requirements

### Requirement: The clear rules hold no rule digest
`ClearRule` in `src/devops_cli/roadmap/stop_clear.py` SHALL hold the members `retry`, `continue` and `merged` only, and `clear_stops` SHALL hold no `digest` parameter.

#### Scenario: The member list and the signature of the stop pass
- **WHEN** a test reads `ClearRule` and the signature of `clear_stops` in `src/devops_cli/roadmap/stop_clear.py`
- **THEN** the member list is `["retry", "continue", "merged"]`, the signature holds no `digest` parameter, and the module holds no `_digest_decision`, no `_new_digest`, and no `_TemplateDigest`

### Requirement: The stop clear module text names three rules
The module text of `src/devops_cli/roadmap/stop_clear.py` MUST name the clear rules `retry`, `continue` and `merged`, and no rule `digest`.

#### Scenario: The search of the rule digest in the module text
- **WHEN** a test reads the source of `src/devops_cli/roadmap/stop_clear.py`
- **THEN** the source holds `retry`, `continue` and `merged`, and holds no word `digest`

### Requirement: A new runner image clears no stop
A new runner image SHALL clear no stop. The stop pass MUST clear no stop of class `provider` because the item records a Job digest. The rules `retry` and `merged` clear a stop of each class.

#### Scenario: A stop of class provider with a recorded Job digest
- **WHEN** a test calls `clear_stops` for an item with a stop of class `provider` at `group 1` and a recorded `implement.job_digest`, with no digest argument
- **THEN** the pass clears no item and writes no comment

## ADDED Requirements

### Requirement: Merged rule clears a plan pull request stop
The clear pass SHALL add the `ClearRule` value `merged` and SHALL clear a Service stop at step `pull request` when the stop names the plan pull request of the item and the change folder of the item is on the default branch. The clear SHALL remove the stop, set Status Planned, and post one comment that names the rule `merged` and the pull request.

#### Scenario: A stopped item whose plan pull request merged
- **WHEN** a test gives an open item with a stop at `pull request`, its plan pull request in `stage.pr`, no `implement.pr`, and its change folder in `planned`, and runs `clear_stops`
- **THEN** the stop is removed, the Status is Planned, and one new comment names the rule `merged` and the plan pull request

### Requirement: Merged rule keeps a stop without a merged plan
The `merged` rule SHALL keep a stop at `pull request` when the change folder of the item is not on the default branch.

#### Scenario: The change folder is not on the default branch
- **WHEN** a test runs `clear_stops` on the item with a stop at `pull request` and its plan pull request on record, with no change folder in `planned`
- **THEN** the item stays Blocked and the record keeps the stop

### Requirement: Merged rule keeps a delivery pull request stop
The `merged` rule MUST NOT clear a stop at `pull request` when the stop names a separate delivery pull request, or when a runner Job wrote the stop (`implement.stop_step` is on record), also when the plan of the item is on the default branch.

#### Scenario: A delivery pull request stop after the plan merge
- **WHEN** a test runs `clear_stops` on an item whose record holds `stage.pr`, a different `implement.pr`, and a stop at `pull request`, and whose change folder is in `planned`
- **THEN** the item stays Blocked and the record keeps the stop

#### Scenario: A runner Job stops before its delivery draft exists
- **WHEN** a test runs `clear_stops` on an item whose record holds `stage.pr`, no `implement.pr`, a stop at `pull request` and `implement.stop_step`, and whose change folder is in `planned`
- **THEN** the item stays Blocked, the record keeps the stop, and the pass posts no comment

### Requirement: Merged rule keeps a stop at another step
The `merged` rule MUST NOT clear a stop at a step other than `pull request`, also when the change folder of the item is on the default branch.

#### Scenario: A stop at another step with a merged plan
- **WHEN** a test runs `clear_stops` on an item with its change folder in `planned`, its plan pull request on record, and a stop at `group 1`
- **THEN** the item stays Blocked and the record keeps the stop

### Requirement: Merged rule keeps a claimed, held or person-set stop
The `merged` rule SHALL use `is_service_stop`, so a claimed item, a runner Job that holds the item and a Blocked label that a person set keep their stop.

#### Scenario: A claimed item and a held Job with a merged plan
- **WHEN** a test runs `clear_stops` on a claimed item and on an item that a runner Job holds, each with a stop at `pull request` whose plan pull request merged
- **THEN** both items stay Blocked and keep their stops

#### Scenario: A Blocked label that a person set with a merged plan
- **WHEN** a test replaces the Status label of an item with a plan pull request stop and a merged plan by a person-set Blocked label
- **THEN** the item stays Blocked and the clear pass sends no write for it

### Requirement: Merged rule sends no request for a stop it does not clear
The `merged` rule SHALL read the stop and the plan from the cached item and the `PlannedChanges` value, and SHALL send no GitHub request for a stop that it does not clear.

#### Scenario: A stop outside the merged rule
- **WHEN** a test runs `clear_stops` on a fake store with a stop at another step and a merged plan
- **THEN** the fake store records no fresh item read and no request for the `merged` rule

### Requirement: Stops spec and workflow document name the merged rule
The stops specification and `docs/ROADMAP_WORKFLOW.md` SHALL name the clear rule `merged` and MUST remove the statement that a plan merge writes no Status for a Blocked item.

#### Scenario: The workflow document and stops specification name the rule
- **WHEN** a check reads `docs/ROADMAP_WORKFLOW.md` and `openspec/specs/roadmap-implement-job/stops/spec.md`
- **THEN** both name the clear rule `merged`, and the workflow document holds no statement that a plan merge writes no Status for a Blocked item
