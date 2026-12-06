## MODIFIED Requirements

### Requirement: The refine reply can defer a part of the item
The refine reply SHALL accept the key `deferred`: a list of at most 3 parts, each with a non-empty `title`, `problem`, `why_deferred`, and non-empty `acceptance_criteria` list (`ReplyText`). The key SHALL default to an empty list. The reply SHALL be refused when a part has another key (including `body`), when any required field is empty, or when the list holds more than 3 parts.

#### Scenario: A reply with two parts
- **WHEN** a reply gives `deferred` with two parts, each with `title`, `problem`, `why_deferred`, and `acceptance_criteria`
- **THEN** the proposal holds both parts in order

#### Scenario: A reply with four parts
- **WHEN** a reply gives `deferred` with four parts
- **THEN** the reply fails validation

#### Scenario: A reply with the legacy body key
- **WHEN** a reply gives a deferred part holding `title` and `body`
- **THEN** validation fails with `extra_forbidden` at `deferred.0.body`

#### Scenario: A reply without the key
- **WHEN** a reply gives no `deferred`
- **THEN** the proposal holds no part, and the round behaves as it did before

### Requirement: Refine files each deferred part through intake when it sets the item Ready
When refine plans an item Ready with deferred parts, it SHALL make one intake plan for each part, with a candidate that has no `source`, and `--confirm` SHALL file the parts through intake before refine writes the section or the status. The body of each new issue SHALL contain `Split from #<issue>.`, `## Problem`, `## Why deferred`, and `## Acceptance criteria`, each separated by a blank line with one `- ` bullet line per criterion. Refine SHALL file no part for an item that is not Ready, SHALL set Status and Priority through intake only, and SHALL set no milestone.

#### Scenario: Two parts on a Ready item
- **WHEN** a round with `--confirm` refines a New item whose proposal is complete and holds two deferred parts, and intake places both
- **THEN** two issues exist with the part titles, their bodies hold `Split from #<issue>.`, `## Problem`, `## Why deferred`, and `## Acceptance criteria` headings with `- ` criterion lines, and the item is Ready

#### Scenario: An item that stays New
- **WHEN** the proposal holds an open question and one deferred part
- **THEN** refine files no issue, and the item stays New with the next step `person`

#### Scenario: A plan without `--confirm`
- **WHEN** a round plans an item with a deferred part and does not confirm
- **THEN** the plan holds the intake plan of the part and the store holds no new issue
