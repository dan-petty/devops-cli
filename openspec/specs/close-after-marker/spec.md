# close-after-marker Specification

## Purpose

A close-after marker sets a not-before time for the close of a quiet alert issue.

## Requirements

### Requirement: The marker sets a not-before time
The Service SHALL NOT close an alert issue before the time of the latest valid close-after marker of a person with write access.

#### Scenario: Future marker
- **WHEN** the marker time is later than the current time and the alert is quiet
- **THEN** the issue stays open

#### Scenario: Past marker
- **WHEN** the marker time is earlier than the current time and the alert is quiet
- **THEN** the issue closes

#### Scenario: Marker of a user without write access
- **WHEN** the author association of the marker comment is `NONE`
- **THEN** the marker has no effect

### Requirement: The command posts the marker
`devops roadmap close-after` SHALL post one comment with the marker on the issue, with `--confirm`.

#### Scenario: Set a marker
- **WHEN** `devops roadmap close-after 10579 2026-12-18T23:04Z --confirm` runs
- **THEN** the issue gets one comment with the marker
