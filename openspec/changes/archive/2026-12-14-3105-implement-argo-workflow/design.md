# Design

## Decisions
- **Three ordered step pods (`prepare`, `agent`, `publish`)**: Each phase runs in its own pod under `roadmap-implement` so `retryStrategy` (`limit: "3"`, `expression: "asInt(lastRetry.exitCode) == 75"`) repeats only the failed phase.
- **Single PVC with subPath separation**: A single `volumeClaimTemplates` entry (`run`, 10Gi, `volumeClaimGC: OnWorkflowCompletion`) mounts `subPath: run` at `/run/roadmap` and `subPath: state` at `/run/roadmap/state`. `agent` omits the `state` mount and never accesses `state/`, while `publish` mounts both `run` and `state` read-only. No separate `subPath: out` mount is used because `RunFolders.make_out()` creates `/run/roadmap/out`.
- **Minimal Workflow submit spec**: `implement_workflow()` sends only `workflowTemplateRef: {name: roadmap-implement}` and `arguments` so `roadmap-service-workflows` admits every `CREATE` without allowing arbitrary pod overrides.
- **Scoped Workflow UPDATE policy**: Role `roadmap-service-jobs` adds `patch` on `argoproj.io/workflows` (never `workflowtemplates`), and `roadmap-service-workflows` restricts `UPDATE` by `roadmap-service` to `spec.activeDeadlineSeconds` (1 to 14400), `spec.shutdown == "Terminate"`, and the three progress/stall annotations while keeping `workflowTemplateRef` and `arguments` immutable.
- **Queued Workflow stall exemption**: `implement_deadline.py` skips Workflows that do not yet have a `Running` Pod node (`has_running_pod=False`) so a Workflow waiting on the item mutex or `agent` semaphore is never prematurely terminated.

## Rejected alternatives
- **Single pod with init containers (like `roadmap-stage`)**: Cannot retry `agent` or `publish` independently when one step exits 75, and cannot release the 16Gi memory request between phases.
- **Deleting CronJob `devops-cli-runner`**: Still required by `fix-checks`, `fix-conflict`, `review`, `docs-audit`, `infra-plan`, and `infra-apply`.
- **Granting `get` on `workflowtemplates` to `roadmap-service`**: Unnecessary and violates least privilege (`#6592`); `implement.job_digest` is cleared on Workflow submission.
