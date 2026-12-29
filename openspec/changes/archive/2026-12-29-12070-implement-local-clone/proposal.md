# Proposal: #12070

## Why

The agent step of `roadmap-implement` runs under gVisor, and its clone is on a volume claim. gVisor cannot share a claim with the sandbox, so it asks the node at each file access. In a test, `pre-commit` took 37 s to 38 s and not 5 s. The stage job, whose clone is on a shared `emptyDir`, does not have this cost.

## What Changes

- The agent step of `roadmap-implement` copies the clone to the data folder of the runner and works there. That folder is on the volume `home`, which gVisor holds in the sandbox.
- At each end of the run, also after a stop signal, the issue branch goes back to the clone on the claim. `publish` and a retry of the step read it there.
- `docs/CLUSTER.md` tells where the agent works and why.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-templates`: the volume of the clone in which the implement agent works.

## Impact

- A file that no commit holds stays in the copy. `publish` reads commits only. A retry of the step starts from the last commit.
- A stop signal ends the agent step with exit code 75, so Argo starts it again. Before, the step ended with exit code 143, and no retry followed.
- A kill that the process cannot catch, such as an out-of-memory kill, loses the commits of the run. No retry follows such a kill.
- The volume `home` holds the clone too. A full checkout of devops-cli with its virtual environment takes 1.5 GB, and the limit of the volume is 8 GiB.

## Feasibility

**Premise verdict:** holds. Measured on 2026-12-29 with 4 CPU and 9 GiB, on the node that runs the agent pods, with the gVisor platform `kvm`:

| Command | runc | gVisor, clone not shared | gVisor, clone shared |
|---|---|---|---|
| 5 x `git status` | 1.6 to 2.3 s | 20.4 to 21.8 s | 2.7 s |
| `pre-commit` on 2 files | 4.5 to 5.2 s | 37.4 to 38.4 s | 4.6 to 5.3 s |
| `pytest`, 32 tests, second start | 26.6 to 26.8 s | 38.0 to 40.3 s | 30.5 s |

## Existing Tool Considered

`git fetch` and `shutil.copytree` cover the copy and the way back. The mount annotations of gVisor accept no claim.
