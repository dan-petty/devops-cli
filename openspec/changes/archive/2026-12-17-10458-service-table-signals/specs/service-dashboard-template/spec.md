## ADDED Requirements

### Requirement: A table can name its pods
`ServiceSpec` SHALL take the optional field `pods`, a pattern of pod names. Each saturation,
capacity and log query SHALL read the pods with this pattern in place of the pattern of `kind`. A
pattern with a quote, a backslash or a newline, or with `variables`, SHALL be refused.

#### Scenario: A table of runner Jobs
- **WHEN** a spec sets `pods`
- **THEN** each query that selects pods uses that pattern
