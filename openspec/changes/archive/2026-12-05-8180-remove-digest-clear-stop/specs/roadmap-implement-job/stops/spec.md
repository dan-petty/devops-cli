## REMOVED Requirements

### Requirement: A new runner image clears a stop of a retry class
**Reason**: The `digest` clear rule is removed because image digest changes do not establish that a failure cause was fixed (#8180).

### Requirement: A clear by digest keeps its record and stays within limits
**Reason**: The `digest` clear rule and its limits (`digest_clears_per_class`, `digest_clears_per_item`) are removed (#8180).

### Requirement: A clear by digest writes one comment in a day
**Reason**: The `digest` clear rule and its comment rate limit (`implement.digest_clear_commented_at`) are removed (#8180).

### Requirement: A retry from a person clears a stop at once
**Reason**: Replaced by the runner-image-independent person retry requirement below (#8180).

## MODIFIED Requirements

### Requirement: A stop that no rule clears lists its comments only after a change
The round SHALL list the comments of a Blocked stop only when the `updated_at` of the issue is not the one of the last listing that the process holds for it, and SHALL read the issue again only when a rule holds.

#### Scenario: Three stops that nothing clears
- **WHEN** three items are Blocked and no rule clears them, in the first round of a process
- **THEN** the round sends three listings of comments and reads no issue

#### Scenario: A later round with no change
- **WHEN** a later round finds the same three stops with the same `updated_at`
- **THEN** the round sends no listing of comments

#### Scenario: A retry after the first round
- **WHEN** the owner comments `implement: retry` on one of the stops
- **THEN** the next round lists the comments of that issue only, and clears its stop

## ADDED Requirements

### Requirement: A retry from a person clears a stop immediately
A comment `implement: retry` of the owner, a member or a collaborator, made after the last comment of the job, SHALL clear the stop of a Blocked item in the next round. The comment of the Service SHALL name the retry rule.

#### Scenario: A retry when the runner image is unchanged
- **WHEN** an item is Blocked and the owner comments `implement: retry`
- **THEN** the round clears the stop, comments the retry rule, and creates a Job

#### Scenario: A retry from a stranger
- **WHEN** a user who is not the owner, a member or a collaborator comments `implement: retry`
- **THEN** the item stays Blocked

### Requirement: The clear rules hold no rule digest
`ClearRule` in `src/devops_cli/roadmap/stop_clear.py` SHALL hold the members `retry` and `continue` only, and `clear_stops` SHALL hold no `digest` parameter.

#### Scenario: The member list and the signature of the stop pass
- **WHEN** a test reads `ClearRule` and the signature of `clear_stops` in `src/devops_cli/roadmap/stop_clear.py`
- **THEN** the member list is `["retry", "continue"]`, the signature holds no `digest` parameter, and the module holds no `_digest_decision`, no `_new_digest`, and no `_TemplateDigest`

### Requirement: The stop clear module text names two rules
The module text of `src/devops_cli/roadmap/stop_clear.py` MUST name the clear rules `retry` and `continue` and no rule `digest`.

#### Scenario: The search of the rule digest in the module text
- **WHEN** a test reads the source of `src/devops_cli/roadmap/stop_clear.py`
- **THEN** the source holds `retry` and `continue`, and holds no word `digest`

### Requirement: A new runner image clears no stop
The stop pass MUST clear no stop of class `provider` when the item records a Job digest.

#### Scenario: A stop of class provider with a recorded Job digest
- **WHEN** a test calls `clear_stops` for an item with a stop of class `provider` and a recorded `implement.job_digest`, with no digest argument
- **THEN** the pass clears no item and writes no comment

### Requirement: The digest clear module is gone
The module `src/devops_cli/roadmap/digest_clears.py` MUST NOT exist and `src/devops_cli/roadmap/stage/stage.py` MUST read no `has_digest_clear`.

#### Scenario: The import of the digest clear module and the call in priority_order
- **WHEN** a test imports `devops_cli.roadmap.digest_clears` and reads the source of `src/devops_cli/roadmap/stage/stage.py`
- **THEN** the import raises `ModuleNotFoundError` and the source holds no `has_digest_clear`

### Requirement: The clear limits and the settings hold no digest clear field
`ClearLimits` in `src/devops_cli/roadmap/stop_clear.py` SHALL hold the field `continuations` only, and the settings model MUST hold no `digest_clears_per_class` and no `digest_clears_per_item`.

#### Scenario: The field list of ClearLimits and the settings model
- **WHEN** a test reads `ClearLimits` in `src/devops_cli/roadmap/stop_clear.py` and the model of `roadmap.implement` in `src/devops_cli/config/settings.py`
- **THEN** the field list is `("continuations",)` and the model holds no field `digest_clears_per_class` and no field `digest_clears_per_item`

### Requirement: No digest clear name stays in the tree
The source, the tests, the manifests, the documents and the spec SHALL hold no name `digest_clear`, no `has_digest_clear`, no `stop_clear_digest` and no `CONST_ROADMAP_STOP_CLEAR_COMMENT_WINDOW_HOURS`.

#### Scenario: The search of the names
- **WHEN** a check runs `git grep -niE "digest_clear|has_digest_clear|stop_clear_digest|CONST_ROADMAP_STOP_CLEAR_COMMENT_WINDOW_HOURS" -- src tests k8s docs openspec/specs CONTEXT.md`
- **THEN** the command prints no line
