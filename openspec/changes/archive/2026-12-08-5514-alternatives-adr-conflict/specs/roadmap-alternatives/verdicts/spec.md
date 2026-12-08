## ADDED Requirements

### Requirement: Job record key, block line, and plan-mode default for ADR conflicts
`decode_job_record` SHALL retain `alternatives.adr_conflict`, confirmed conflicts SHALL write `alternatives.adr_conflict`, emit a check block line naming the ADR and option, and respect `roadmap.alternatives.adr_conflicts` (`off`, `plan`, `on`; default `plan`) so `plan` changes no next step, label, or status.

#### Scenario: Decode, block line, and plan-mode behavior
- **WHEN** `decode_job_record` decodes a record holding `alternatives.adr_conflict` and `alternatives` runs in default mode `plan` on an item with a confirmed conflict
- **THEN** the decoded record retains `alternatives.adr_conflict` with the ADR number, the block displays the ADR and option, and the item keeps its existing next step, labels, and status
