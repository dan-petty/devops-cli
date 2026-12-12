# Design

## Decisions
- The probe lives in the Service, not in a `devops k8s` command. The Service sends the request as `system:serviceaccount:devops:roadmap-service`, the only user that `matchConditions` of the policy selects, so no impersonation right is needed. Role `roadmap-service-jobs` grants `create` on `jobs`, and a dry-run create needs no other verb.
- Each probe body comes from the builder that the real submit calls: `runner_job` with `_options(unit)` for the 6 runner kinds, and the new `stage_job_call` for the stage kind. The implement kind gets a pure `implement_unit` taken out of `_create`. So a change of a real body changes the probe body, and no copy drifts.
- The probe calls `ClusterJobs.create(..., dry_run=True)` and never `launch()`. `launch()` raises while a Service poll pause is active, so a maintenance pause would look like a refusal.
- A probe name keeps the prefix of its kind and is used only by the probe: a dry-run create of a name that exists gets 409 and no admission decision. A 409 is no refusal.
- The gauge `devops_cli_service_job_create_refused{row, repo}` is 1 when the API refused the last dry run or the last real create of the row with HTTP 403 or 422, and 0 after a create that the API accepted. A 409 or a failure of the connection leaves it as it was, because neither tells about the policy. The name says "create refused", because RBAC gives 403 and a schema error gives 422 too. The Service logs the message of the API server at ERROR with the row and the repository.
- The probe runs as a task of the Service next to the rows: it starts before the workers start, so before the first round, and it does not read the round hold. An hour later it runs again, because a Kubernetes upgrade can change the CEL type check (#7713).
- The probe uses the first repository of `service.repos` for the five repository rows, and the first repository of `infra.repos` for `infra-plan` and `infra-apply`. The only repository pin of the stage rules is that the token repository equals `--repo`, so one probe for each repository adds nothing.
- The alert is critical with `for: 0m`, because a refused create stops every Job of its row.
- The text fixes of the owner comment go in the same pull request, because the change edits `docs/CLUSTER.md` and the policy text, and the owner refuses a pull request that changes only documents. They change no CEL expression.

## Rejected alternatives
- A `devops k8s` command that impersonates the Service (form 1 of the issue). It needs the right to impersonate, runs only when a person or a job calls it, and the owner comment of 2026-12-12 puts the check in the Service. The refusal of #9486 lasted about 18 hours because nothing ran the check.
- A validator in the devtools image (form 2). Kyverno CLI and a CEL runner are not in the image, and `cel-expr-python` was removed in #9139. It finds the defect before the merge only for the policy rules that it can evaluate, and it needs a copy of the `matchConditions` logic. The owner comment keeps it as a later step.
- A gauge for the admission policy only. HTTP 403 comes from RBAC too and 422 from a schema error, so a name with "admission" would mislead. Prometheus has no series `apiserver_validating_admission_policy_check_total` (owner comment of 2026-12-12), so the Service reads the status itself.
- One probe for each repository. The stage rules pin only the token repository to `--repo`, so 7 requests each hour cover the kinds and 7 times the repositories would add nothing.
