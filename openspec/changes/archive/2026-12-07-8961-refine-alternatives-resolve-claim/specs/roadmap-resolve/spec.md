## MODIFIED Requirements

### Requirement: Candidate selection filters, causes, and ordering
`resolve` SHALL select open items across `service.repos` carrying any question cause (`premise` doubt, poor standards fit, `refine.next_step` person, refused judge, `Pending a person` criterion, `stage.pending` mark, or unanswered trusted comment), skipping Blocked, started, items claimed by `owner/human` or `owner/agent` (`claimed_by`), untrusted, tracker, consolidated group member, 24h person-edited, 24h resolve-answered, 15m refine-read, and unchanged-input-hash items.

#### Scenario: Filters, causes, and order
- **WHEN** selection runs on open items mixing excluded states, all seven causes, and varying priority, blocked counts, and wait ages
- **THEN** excluded items are skipped, all seven causes are included, and selected items sort by `(priority, -blocked_count, -wait_age)`

#### Scenario: Human and agent claims are excluded while service claim stays eligible
- **WHEN** `_is_eligible_item` inspects an eligible New item free of claim, with `owner/service`, with `owner/human`, and with `owner/agent`
- **THEN** it returns True for free and `owner/service` and False for `owner/human` and `owner/agent`
