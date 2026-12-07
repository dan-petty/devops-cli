## ADDED Requirements

### Requirement: Alternatives leaves out a claimed item
`alternatives.select_items` without `--item` SHALL skip any item claimed by `owner/human` or `owner/agent` (`claimed_by(item) is None`), while keeping items labelled `owner/service`.

#### Scenario: Human and agent claims are skipped while service claim stays eligible
- **WHEN** eligible New items hold `owner/human`, `owner/agent`, and `owner/service`
- **THEN** `alternatives.select_items` selects only the `owner/service` item
