## ADDED Requirements

### Requirement: Service row submits one alternatives Workflow per selected item
The Service `alternatives` row SHALL submit one `roadmap-alternatives` Workflow per selected item without waiting, named from repository, row, item and body hash. It SHALL delete an ended Workflow of that name first, recover from 409, make no model call in the Service pod, and keep coverage gauges and `brain-sync`.

#### Scenario: Two due items are submitted without waiting
- **WHEN** `_run_alternatives_adapter` runs for a repository with 2 due items, a fake Workflow client, a fake model and a fake brain sync
- **THEN** the row creates 2 Workflows from template `roadmap-alternatives`, deletes any ended Workflow of the same name first, recovers from a 409 on a repeat create, makes no model call, makes no wait call, emits the coverage gauges and calls `sync_alternatives_round` once

### Requirement: One-item alternatives pod execution with `--job-item`
`devops roadmap alternatives --job-item <n>` SHALL check item `<n>` only when `select_items` returns it with round limits and no `item_number`, SHALL shallow-clone HEAD when `--source` is omitted, SHALL read the brain digest before its model call, SHALL count requests in shared request windows, and SHALL use only `ServiceRow.ALTERNATIVES` token permissions. `--item <n>` SHALL still force a check of a current item.

#### Scenario: Pod checks a due item and skips a current item
- **WHEN** `devops roadmap alternatives --job-item <n> --confirm` runs with no `--source`
- **THEN** if `<n>` is in the round selection, it clones with depth 1, reads deployed inventory paths, reads the brain digest before its model call, records requests in the shared request windows, requests only `ServiceRow.ALTERNATIVES` token permissions, and writes one record, verdict block and comment; if `<n>` is current and not selected, it writes nothing
