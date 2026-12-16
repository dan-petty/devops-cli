# Design

## Decisions

- **The plan says it in one line.** The stage prompt asks for a line that starts with `**Premise false:**` in `## Feasibility`. `publish` also reads the sentence forms `premise is false` and the one of plan pull request #10228, `The alert of the issue no longer exists`. A probe of 412 change folders of `openspec/changes/` gave no match.
- **The return uses the writer of the round.** `publish` gives a `FalsePremise` to `StageWriter.settle`, which calls `apply_return` with the next step `edit`, as for a false premise of the body.
- **The merged changes come from `git log`.** A squash commit takes the body of its pull request (`CONTRIBUTING.md`, The Body Is the Commit Message), so `git log --grep` in the clone of `prepare` finds them with no GitHub search.
- **Each alert plan names a cause.** A rule for each plan of an alert issue covers a lower severity, a higher threshold, a deleted pod and a run that ends `Succeeded`, with no judgment of a diff that does not exist at plan time.

## Rejected alternatives

- **A model call that judges the Feasibility text.** The container `main` of `k8s/devops/workflowtemplate-stage.yaml`, which runs `publish`, holds the App key and no model key.
- **A read of the Alertmanager in `prepare`.** `k8s/devops/networkpolicy-roadmap-incident.yaml` gives port 9093 to the pods `roadmap-incident` only.
- **A check of which alert plans only change the signal.** The plan holds no diff, so the check would read the intent from prose.
