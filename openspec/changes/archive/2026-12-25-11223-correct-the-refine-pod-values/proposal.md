# Proposal: #11223

## Why

`openspec/specs/roadmap-refine-pods/spec.md` gave values that the WorkflowTemplate `roadmap-refine` does not have: the semaphore key `agent`, 3600 seconds before the delete of a Workflow that succeeded, and four resource sizes. The template has the key `refine` and 600 seconds since #10813. A size also belongs in the manifest, so a spec that repeats it becomes wrong at the next change of the size.

## What Changes

- The spec names the semaphore key `refine` and `secondsAfterSuccess: 600`.
- The spec gives the rule for the resources, and no size: each value is a literal in the manifest, and the memory fits the smallest node.
- The scenario of the template no longer asks a test to read the file. `kubeconform` and `argo-lint` prove the manifest.

## Capabilities

### Modified Capabilities

- `roadmap-refine-pods`: the lane, the lifetime and the resources of the refine pod.

## Impact

- Only the spec changes. The template and its tests do not change.

## Feasibility

**Premise verdict:** holds

- `git grep -nE 'key: refine|secondsAfterSuccess' -- k8s/devops/workflowtemplate-roadmap-refine.yaml` gives the key `refine` and 600.

## Existing Tool Considered

No tool applies: the change corrects one spec. Cost to build: about 5,000 tokens.
