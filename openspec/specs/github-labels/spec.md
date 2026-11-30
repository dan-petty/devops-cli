# github-labels Specification

## Purpose

Defines declarative GitHub label synchronization rules for `.github/labels.yml`, including `removed` deprecated labels, pre-sync validation against desired and issue-form labels, and live deletion / zero-request dry-run planning (#5503).

## Requirements

### Requirement: Delete held removed labels
`sync_repository_labels` SHALL delete each label in `removed` that exists in the repository and SHALL keep all desired labels.

#### Scenario: The sync deletes wontfix and keeps bug
- **WHEN** the repository holds `wontfix` and `bug`, `removed` holds `wontfix`, and `desired` holds `bug`
- **THEN** `sync_repository_labels` deletes `wontfix` once and sends no delete request for `bug`

### Requirement: Refuse removed labels that conflict with desired or issue-form labels
`validate_removed_labels` MUST raise `ValidationError` and send zero requests whenever a label in `removed` appears in `desired` or in an issue form.

#### Scenario: Conflict stops the sync before any request
- **WHEN** a removed label appears in `desired` or an issue form template
- **THEN** `validate_removed_labels` raises `ValidationError` and zero GitHub requests run
