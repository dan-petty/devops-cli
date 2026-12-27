## ADDED Requirements

### Requirement: A pending value that is no record stops no purge
`purge_entry` SHALL pass over a pending value that is no JSON object or that no parser reads, and SHALL raise nothing for it. It SHALL then delete each other pending copy of the entry, rewrite the matching job digests, write the `purged` deny and `purged_at`, and rewrite the files on disk. A pending field whose name is the purged id SHALL go with each value.

#### Scenario: A damaged value beside a copy
- **WHEN** the pending hash holds a value of `[]`, `7`, `"x"`, `null`, 5,000 digits or 200,000 levels of lists beside a copy of the entry, and a test purges the entry
- **THEN** the entry and its copy are gone, the damaged field stays, the digest does not name the entry, the deny and `purged_at` are there, and the store got `BGREWRITEAOF` and `BGSAVE`
