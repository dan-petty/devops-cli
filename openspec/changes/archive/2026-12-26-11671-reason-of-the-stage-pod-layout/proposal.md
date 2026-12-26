# Proposal: Give the present reason of the stage pod layout

## Why

Two texts said that an init container that works for more than 15 minutes fires the alert `KubePodNotReady`. The rule changed after #10284: it leaves out a `Pending` pod whose init container runs. A person who reads the old texts chooses the more complex layout for a new template.

## What Changes

- The comment above `initContainers` in `k8s/devops/workflowtemplate-stage.yaml` and the item "Template" of the stage Jobs in `docs/CLUSTER.md` name the two states of the rule. A `Running` pod with an ended container of its `containerSet` fires. A `Pending` pod whose init container runs does not.
- Both texts say that the alert gives no reason to keep `agent` in the `containerSet`, and that a new template can use an init container for each phase before `publish`, as `roadmap-refine` does.

## Capabilities

No requirement changes: only a comment and a document change.

## Impact

The layout of the template stays as it is, so no pod changes.

## Existing Tool Considered

The change corrects two texts and builds nothing, so it needs no tool.
