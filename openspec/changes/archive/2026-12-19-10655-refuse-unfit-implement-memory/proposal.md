# Proposal: #10655

## Why
An implement Workflow whose agent pod asks for more memory than any node holds stays Pending to its deadline and does no work (#1286, #1621).

## What Changes
- Before the Service creates an implement Workflow, it reads the memory request of WorkflowTemplate `roadmap-implement` and the allocatable memory of the schedulable nodes.
- It refuses the create through the existing `job_create_refused` path when the request is larger than every node. The item keeps no record and stays due.
- The template ships in the package data. A new ClusterRole gives the Service `get` and `list` on `nodes` and nothing else.

## Capabilities
- `roadmap-implement-memory-fit` (new).

## Impact
Service implement row, its image, and one read-only cluster role.

## Feasibility
The Kubernetes API lists nodes with their allocatable memory. The scheduler overcommits by request, so the check does not model the requests of other pods.

## Existing Tool Considered
The alternatives check found no maintained tool. The change uses the Kubernetes Python client that the Service has.
