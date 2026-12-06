# roadmap-refine/deferred-parts Specification Delta

## MODIFIED Requirements

### Requirement: The refine reply can defer a part of the item
The refine reply SHALL accept `deferred`: at most 3 parts with non-empty `title`, `problem`, `why_deferred`, non-empty `acceptance_criteria`, and an optional `repository` in `<owner>/<name>` form (empty means the item repository).

#### Scenario: A reply with two parts
- **WHEN** a reply gives `deferred` with two parts, each with `title`, `problem`, `why_deferred`, and `acceptance_criteria`
- **THEN** the proposal holds both parts in order

#### Scenario: A reply with a repository
- **WHEN** a reply gives a deferred part with `repository` in `<owner>/<name>` form or omitted
- **THEN** `DeferredPart` validates with the repository or empty string

#### Scenario: A reply with four parts
- **WHEN** a reply gives `deferred` with four parts
- **THEN** the reply fails validation

#### Scenario: A reply without the key
- **WHEN** a reply gives no `deferred`
- **THEN** the proposal holds no part, and the round behaves as it did before

### Requirement: Refine files each deferred part through intake when it sets the item Ready
Refine SHALL plan and file each deferred part against its target repository when `service.repos` holds another named repository, using `Split from #<issue>.` in the item repository and `Split from <owner>/<name>#<n>.` in another repository.

#### Scenario: Two parts on a Ready item
- **WHEN** a round with `--confirm` refines a New item whose proposal holds two own-repository deferred parts
- **THEN** two issues exist in the item repository starting with `Split from #<issue>.`, and the item is Ready

#### Scenario: Cross-repository target in `service.repos`
- **WHEN** a deferred part names another repository held by `service.repos`
- **THEN** `plan_intake` and `apply_intake` target that repository, the new issue starts with `Split from <source_repo>#<n>.`, and the item repository receives no issue

#### Scenario: An item that stays New
- **WHEN** the proposal holds an open question and one deferred part
- **THEN** refine files no issue, and the item stays New with the next step `person`

#### Scenario: A plan without `--confirm`
- **WHEN** a round plans an item with a deferred part and does not confirm
- **THEN** the plan holds the intake plan of the part and the store holds no new issue

### Requirement: A deferred part is linked by a body line, a comment and a record
Refine SHALL NOT link a deferred part as a sub-issue. It SHALL list own-repo issues as `#<n>` and cross-repo issues as `<owner>/<name>#<n>` under `### Moved to new items`, record `<n>` or `<owner>/<name>#<n>` in `refine.deferred`, and read each target store in `_recorded_deferrals`.

#### Scenario: The links of two parts
- **WHEN** refine files two own-repo parts of item 7 as issues 21 and 22
- **THEN** item 7 holds `#21, #22` under `### Moved to new items`, `refine.deferred` holds `21,22`, and its event comment names neither number

#### Scenario: Cross-repository record and reload
- **WHEN** refine files a deferred part in `dan-petty/homelab`
- **THEN** `refine.deferred` holds a `<owner>/<name>#<n>` token and a later round reads it from that repository without filing again

### Requirement: A part that intake cannot place keeps the item New
When a deferred part names a repository absent from `service.repos`, intake has no placement, or the text looks like a secret, refine SHALL NOT set the item Ready, SHALL file no issue, and SHALL set next step `person` with `refine_deferred_refused` naming the title and repository.

#### Scenario: Unconfigured target repository
- **WHEN** a deferred part names a repository absent from `service.repos`
- **THEN** no intake call occurs and the `person` detail names the part title and repository

#### Scenario: Intake skips a part
- **WHEN** a complete proposal holds a deferred part and the intake model gives no usable proposal for it
- **THEN** the item stays New, the next step is `person`, its detail names the part title, and no issue is filed
