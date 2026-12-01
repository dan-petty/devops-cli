## ADDED Requirements

### Requirement: Two jobs have a toolset setting
The settings `roadmap.stage.toolset` and `roadmap.review.toolset` SHALL exist, and the tools of each value SHALL come from the registry. The agent of the implement job SHALL take the tools of the stock `Coder`, which the registry does not name.

#### Scenario: The review default is base
- **WHEN** a test reads the default of `roadmap.review.toolset`
- **THEN** the value is `base`

#### Scenario: The stage setting keeps its two values
- **WHEN** a test reads `roadmap.stage.toolset`
- **THEN** `base` names the nine stage tools, and `extended` names those nine and `references`, `read_issue` and `find_issues`

#### Scenario: A value outside the setting is refused
- **WHEN** a config file or a variable sets a review toolset other than `base`
- **THEN** the settings load fails and the message names the variable

## REMOVED Requirements

### Requirement: The three jobs have a toolset setting
**Reason**: The requirement `Two jobs have a toolset setting` replaces it (#8040).
**Migration**: None.
