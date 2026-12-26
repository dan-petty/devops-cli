## ADDED Requirements

### Requirement: Drift reads the chunker version as the index run does
The drift check SHALL report a file as stale when its cached state holds an older chunker version, or no version. It SHALL NOT report a file that a later chunker version indexed.

#### Scenario: A file of an earlier chunker version
- **WHEN** a file is indexed, the version of the chunker goes up, and `detect_and_sync` runs with `auto_sync`
- **THEN** the report before the sync names the file as stale, the sync indexes it again, and a check with the earlier version reports no drift
