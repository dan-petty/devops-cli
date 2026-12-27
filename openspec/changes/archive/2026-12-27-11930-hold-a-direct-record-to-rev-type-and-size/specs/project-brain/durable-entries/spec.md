## ADDED Requirements

### Requirement: A key of another type stops no purge
`purge_entry` SHALL read the types of all keys of a prefix in one round trip and SHALL pass over a key of another type than the one that the prefix holds. It SHALL write one `brain_purge_left_out` log line with the prefix and the type, and with the name only for a pending key of a known scope.

#### Scenario: A text and a list under the pending prefix
- **WHEN** a key of the pending prefix holds a text and another one a list, beside an entry, a copy and a digest, and a test purges the entry
- **THEN** the copy is gone, the digest does not name the entry, the deny and `purged_at` are there, and no log line holds the text
