# Spec Delta

## REMOVED Requirements

### Requirement: Scanner base and adapters carry no fallback machinery
**Reason**: The requirement asked for the absence of two deleted names and of two texts in the source. A fallback with another name passes that check. Only the outcome of a missing program is behavior.
**Migration**: Replaced by `A registry scan with a missing program has no finding`.

## ADDED Requirements

### Requirement: A registry scan with a missing program has no finding
When no directory of PATH holds the program of a scanner in `ScannerRegistry`, a scan of a target that the scanner can check SHALL have the outcome `unavailable` or `not installed`, and SHALL have no finding.

#### Scenario: No program is on PATH
- **WHEN** `ScannerRegistry.scan_all` runs each registered scanner on a tree, and no directory of PATH holds a scanner program
- **THEN** each outcome is `unavailable`, `not installed` or `not_applicable`, and no outcome has a finding
