# scan-json-stdout Specification

## Purpose
Defines the stdout contract of `devops scan` commands: with `--json` or `--format json`, stdout is a single valid JSON document with no progress output ahead of it.

## Requirements

### Requirement: JSON stdout parses
The system SHALL write a single valid JSON document to stdout for `devops scan trivy`, `scan secrets`, `scan sast`, `scan complexity`, `scan workflows` and `scan aibom` when `--json` or `--format json` is set, and SHALL NOT print a progress line to stdout in that mode. A run that an error ends before its report SHALL write the message of the error to stderr and no document.

#### Scenario: JSON flag
- **WHEN** the user runs `devops scan trivy . --json`
- **THEN** stdout is a single valid JSON document and the command exits 0

#### Scenario: Format option
- **WHEN** the user runs `devops scan workflows . --format json`
- **THEN** stdout is a single valid JSON document and the command exits 0

#### Scenario: AIBOM format option
- **WHEN** the user runs `devops scan aibom . --format json` without `--output`
- **THEN** stdout is a single valid JSON document and the command exits 0

#### Scenario: A complexity scan that an error ends
- **WHEN** a test runs `devops scan complexity <folder> --json` on a folder whose only file is `notes.md`
- **THEN** the command exits 1, stderr holds the error text `zero files`, and stdout is empty

### Requirement: Table stdout keeps progress
The system SHALL print the muted progress line to stdout for a scan command in table mode.

#### Scenario: Table default
- **WHEN** the user runs `devops scan secrets .`
- **THEN** the command prints its muted progress line and exits 0
