# Spec Delta

## ADDED Requirements

### Requirement: The implement selection repairs a missing effort of a planned bug item
When the filter-based implement selection runs, it SHALL find every open item with Status Planned, label `type/bug`, no `effort/*` label, and an active change folder on the default branch. It SHALL derive the Effort from the merged change design, write the `effort/*` label through the roadmap store, and then apply the normal filter and effort passes in the same run.

#### Scenario: A planned bug item with no effort gets a low effort
- **WHEN** an offline implement selection runs for an open Planned bug item with no `effort/*` label and an active change folder on the default branch, and the model returns `low`
- **THEN** the selection writes `effort/low` before the effort filter and selects the item, and the item holds Effort `Low`

#### Scenario: A planned bug item with a high effort stays out of the default set
- **WHEN** an offline implement selection runs for an open Planned bug item with no `effort/*` label and an active change folder on the default branch, and the model returns `high`
- **THEN** the selection writes `effort/high` and selects no item with the default effort set

#### Scenario: The Service implement round repairs the effort and creates the Job
- **WHEN** the Service implement round runs for an open Planned bug item with no `effort/*` label and an active change folder on the default branch, and the model returns `low`
- **THEN** the round writes `effort/low` and creates one implement Job for the item

### Requirement: The derived effort comes from the merged change design
The Effort derivation SHALL use one structured model call on the merged change design of the item: the text of `proposal.md`, `design.md` and `tasks.md` of the active change folder on the default branch, as present. It SHALL NOT use one fixed Effort value or a map from Priority to Effort.

#### Scenario: Small and large designs get different effort
- **WHEN** an offline implement selection gives two open Planned bug items with no `effort/*` label merged change folders of different size, and the structured model returns `low` for one item and `high` for the other
- **THEN** the selection writes `effort/low` to one item and `effort/high` to the other, and writes no constant Effort to both

#### Scenario: A change folder with no design file
- **WHEN** an open Planned bug item has no `effort/*` label and its active change folder on the default branch holds `proposal.md` and `tasks.md` with no `design.md`
- **THEN** the selection makes the structured call with the text of `proposal.md` and `tasks.md` and writes the returned effort

### Requirement: An item that holds an effort keeps it
Implement selection SHALL keep an `effort/*` label that an item holds, SHALL make no Effort derivation call for that item, and SHALL apply the normal filter and effort passes with the held value.

#### Scenario: A planned bug item already has effort high
- **WHEN** an offline implement selection runs for an open Planned bug item with `effort/high` and an active change folder on the default branch
- **THEN** the selection keeps `effort/high`, makes no Effort derivation call, and selects no item with the default effort set

### Requirement: One selection repairs every planned alert bug item without effort
A filter-based implement selection SHALL repair every open Planned bug item that has no Effort label and an active change folder on the default branch in one run, before it judges any item, and not only the items that the filter names. The run SHALL need no manual command.

#### Scenario: Several planned alert items lack effort
- **WHEN** an offline implement selection runs for several open Planned bug items with alert titles, merged plans, and no `effort/*` labels, and the model returns `low`, `medium` and `high` for them
- **THEN** the selection writes one `effort/*` label for each item and selects the items with Effort `Low` and `Medium`, without a manual command

### Requirement: A refined alert item reaches implement selection
A bug item that refine approved and the stage job planned SHALL pass the normal implement selection after selection writes its Effort from the merged change design, and SHALL be selected when that Effort is `Low` or `Medium`.

#### Scenario: A refined alert item has no effort at implement selection
- **WHEN** an offline implement selection runs for a Planned bug item that refine approved and that has a merged change folder and no `effort/*` label, and the model returns `low`
- **THEN** the selection writes `effort/low` and includes the item in the selected targets

### Requirement: The effort setting and the high-effort rule do not change
The repair SHALL NOT change the values of `roadmap.implement.effort`, the default filter, or the rule that leaves `effort/high` out of the default set. Selection SHALL select an `effort/high` item only when the current filter or setting already allows it.

#### Scenario: The default effort filter leaves a high-effort item out
- **WHEN** an offline implement selection runs with the default `roadmap.implement.effort` for an open Planned bug item that already holds `effort/high`
- **THEN** the selection uses `low` and `medium` as the effort set and selects no item

#### Scenario: A configured effort set allows high
- **WHEN** an offline implement selection runs with `roadmap.implement.effort` set to `low` and `high` for an open Planned bug item that already holds `effort/high`
- **THEN** the selection uses the configured effort set and selects the item

### Requirement: A read-only implement selection writes no effort label
A read-only implement selection SHALL write no Effort label and make no Effort derivation call. This includes `devops roadmap implement --plan`, `devops roadmap implement --dry-run`, `devops roadmap explain`, and a selection for one item with `--item`.

#### Scenario: A plan of a planned bug item without effort makes no write
- **WHEN** `devops roadmap implement --plan` or `devops roadmap explain` runs for an open Planned bug item with no `effort/*` label and an active change folder on the default branch
- **THEN** the item keeps no `effort/*` label and no Effort derivation call runs
