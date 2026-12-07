## ADDED Requirements

### Requirement: Refine leaves out a claimed item
`devops roadmap refine` and `select_candidates` SHALL leave out an open item claimed by `owner/human` or `owner/agent` (`claimed_by(item) is not None`), both in a round and with `--item`, listing it as waiting with `NextStep.NONE` and `item_left_claimed`. Items claimed only by `owner/service` SHALL remain selectable.

#### Scenario: A round leaves out human and agent claims and keeps service claims
- **WHEN** the store holds New items labelled `owner/human`, `owner/agent`, and `owner/service`
- **THEN** `select_candidates(store)` selects only the `owner/service` item and lists both claimed items in `waiting` with `item_left_claimed`

#### Scenario: A claimed item with --item or refine_left_out
- **WHEN** `select_candidates(store, item_number=<n>)` and `refine_left_out(store, item)` run on a New item labelled `owner/human`
- **THEN** neither selects it and both return the `item_left_claimed` reason
