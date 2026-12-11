# Design

## Decisions
- Delete the `vulnerabilities:` key with its comment, not only the entries. An empty key reads as null in YAML. SECURITY.md already says how to add the section again.
- Delete the entries before their expiry, so the scan shows at once whether kubectl is clean. A failed scan returns the issue with the finding.

## Rejected alternatives
- Renew the entries: the pinned devtools image holds a fixed kubectl, so a renewal would hide nothing and break the rule of 14 days.
