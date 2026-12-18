# service-workflow-run-record Specification

## Purpose

The Service keeps a run record for each Workflow that it submits, as it does for each Job.

## Requirements

### Requirement: Start record for a submitted Workflow
Each Service step that submits a Workflow SHALL write a run record from the uid of the create response, with the Workflow name, the row, the item and the start time.

#### Scenario: A scoped intake Workflow
- **WHEN** a test submits a scoped intake Workflow for an item through the fake API that returns the uid `8f3c`
- **THEN** the record `roadmap:v1:run:owner/name:8f3c` holds the row `intake` and the item, and the 3 indexes hold the uid.

### Requirement: Reconcile ends the record of a Workflow
The reconcile step SHALL write the end time and the phase of a Workflow that ended, and `gone` for a Workflow that the cluster no longer holds.

#### Scenario: A Workflow that ended, then left the cluster
- **WHEN** a test ends the Workflow with the phase `Succeeded` and runs `reconcile_runs`, then deletes the Workflow and runs it again
- **THEN** the record holds the end time and the state `succeeded` after the first run, and `gone` after the second.
