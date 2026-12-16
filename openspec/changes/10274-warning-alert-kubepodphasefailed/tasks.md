# Tasks

## 1. Set the project-review pod GC strategy

Kind: manifests. Reads: `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/admissionpolicy-workflowtemplate.yaml`, `openspec/specs/roadmap-project-review-schedule/spec.md`. Changes: `k8s/devops/workflowtemplate-project-review.yaml`.

- [ ] 1.1 Change `spec.podGC.strategy` from `OnWorkflowSuccess` to `OnPodCompletion` in `k8s/devops/workflowtemplate-project-review.yaml:34`. Leave `activeDeadlineSeconds`, `ttlStrategy`, the templates and the CronWorkflow unchanged.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [ ] 1.2 Run the manifest validators of the devops base.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Integration checks

Kind: other. Reads: `Makefile`. Changes: none.

- [ ] 2.1 Run the lint target of the repository.
  - Verification: `$ make lint`
- [ ] 2.2 Prove that the change folder is valid. Both commands are regression guards: they pass on the base too.
  - Verification (regression guard): `$ openspec validate 10274-warning-alert-kubepodphasefailed --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10274-warning-alert-kubepodphasefailed` after every task is ticked and the checks pass.
- Pending an agent: after Argo CD syncs Application `devops`, from 1 minute after the release to 24 hours after the release, run `kubectl get workflowtemplate project-review -n devops -o jsonpath='{.spec.podGC.strategy}'`. It must print `OnPodCompletion`. The review agent posts the result in one comment on #10274.
