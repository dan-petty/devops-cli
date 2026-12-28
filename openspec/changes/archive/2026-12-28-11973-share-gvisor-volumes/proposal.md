# Proposal: #11973

## Why

The agent pods of `roadmap-stage` and `roadmap-implement` run under RuntimeClass `gvisor` since #11325. gVisor asks the node at each file access of a volume, so commands that read many files are slow. In the first units, the longest `pre-commit` run took 93 s to 99 s. The median under runc is 41 s.

## What Changes

- The template of `roadmap-stage` gets the mount annotations of gVisor for the volumes `run`, `agent-tmp` and `agent-home`.
- The template `agent` of `roadmap-implement` gets them for the volumes `tmp` and `home`.
- `docs/CLUSTER.md` gives the reason and the measured times.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-templates`: the volumes that an agent pod under gVisor shares in the sandbox.

## Impact

- The files of these volumes are in one file on the node for each volume. A person on the node cannot read them one by one.
- The volume `run` of `roadmap-implement` is a claim, which gVisor does not share. Git work in that clone stays slower than under runc.
- The isolation does not change: `state` and `agent-state` stay separate mounts.

## Feasibility

**Premise verdict:** holds. Measured on 2026-12-27 in test pods with the runner image v0.449.2 and 2 CPU, on the node that runs the agent pods:

| Command | runc | gVisor | gVisor with the annotations |
|---|---|---|---|
| 5 x `git status` | 3.0 s | 15.8 s | 4.6 s |
| `devops docs check` | 31.8 s | 71.0 s | 50.7 s |
| `pre-commit install-hooks` | 40.6 s | 80.6 s | 67.3 s |
| CPU loop | 4.4 s | 4.4 s | 4.4 s |

## Existing Tool Considered

The mount annotations of gVisor cover the need. The nodes pass them to `runsc` already, so no new tool is necessary.
