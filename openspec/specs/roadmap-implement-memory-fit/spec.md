# roadmap-implement-memory-fit Specification

## Purpose

The Service refuses an implement Workflow that no node can hold.

## Requirements

### Requirement: Refuse a create that fits no node
The Service SHALL refuse the create of an implement Workflow when the memory request of the template is larger than the allocatable memory of every schedulable node, and SHALL read both values at run time with no size table in code.

#### Scenario: No node holds the request
- **WHEN** the largest allocatable memory of a schedulable node is below the request of the template
- **THEN** the Service creates no Workflow, logs `job_create_refused`, and keeps no record on the item

#### Scenario: One node holds the request
- **WHEN** one schedulable node has at least the request as allocatable memory
- **THEN** the Service creates the Workflow
