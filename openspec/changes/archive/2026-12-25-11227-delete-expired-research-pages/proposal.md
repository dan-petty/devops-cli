# Proposal: #11227

## Why

Each page of the collection `devops_research` has an `expiry`, 30 days after its fetch. Qdrant has no expiry of its own, and no code calls `ResearchStore.expire()`. A search leaves an expired page out, but the page and its vector stay, so the collection has no limit.

## What Changes

- The roadmap Service deletes the expired pages when it starts its rows, and then every 24 hours.
- The loop of the hourly probe of the Job creates becomes a loop for each periodic step. A step that fails logs one ERROR line and stops no other step.
- A Service with no `qdrant.url` and a preview Service get no such step.

## Capabilities

### Modified Capabilities

- `research-store`: two requirements for the daily delete.

## Impact

- Source: `src/devops_cli/server/service.py`, `src/devops_cli/commands/serve.py`, `src/devops_cli/ai/research/store.py`.
- Documentation: `docs/CLUSTER.md`.
- No new CronJob, Secret, setting or permission.

## Feasibility

**Premise verdict:** holds.

- `git grep 'expire(' -- src tests` finds only the definition and one test.
- Only `deployment/roadmap-service` and WorkflowTemplate `roadmap-refine` read Secret `qdrant-research-token`. The pod of `brain-daily` has no Qdrant key, and CronJob `research-sweep` has the read-only key. `roadmap-refine` runs for an item and not on a schedule. So the Service is the one holder of the token that can do the work on a schedule.

## Existing Tool Considered

Qdrant has no time limit for a point. The change calls the delete by filter that the store already has.
