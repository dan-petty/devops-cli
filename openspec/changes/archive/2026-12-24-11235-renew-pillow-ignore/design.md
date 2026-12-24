# Design

## Decisions
Renew the entry for 3 days, as SECURITY.md, "A finding with no fix", permits. The entry and its renewals last at most 14 days in all, to 2027-01-05.

## Rejected alternatives
- **Read the `uv audit` entries only when the scanner `uv-audit` runs.** Rejected: `devops scan report` has no such scanner, so no check would show the end of an entry.
- **Renew the entry to 2027-01-05.** Rejected: the rule permits 3 days for each renewal.
