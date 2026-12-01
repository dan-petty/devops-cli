## ADDED Requirements

### Requirement: The implement filter is a setting
The setting `roadmap.implement.filter` SHALL hold the label filter of the implement job, as entries `family=value`, with the default `status=ready` and `status=planned`. A run with `--filter` SHALL use the entries of the option instead.

#### Scenario: A type that the setting names
- **WHEN** the setting adds `type=bug` and `type=security`, and a Staged Ready feature and a Staged Ready security item of low effort are there
- **THEN** the plan selects the security item, and the feature is not in the plan

#### Scenario: A bad entry
- **WHEN** the setting holds an entry of a family that the filter does not have
- **THEN** the settings load refuses it and names the entry
