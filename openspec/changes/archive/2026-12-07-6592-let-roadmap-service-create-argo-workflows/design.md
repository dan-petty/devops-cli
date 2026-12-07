# Design

## Decisions

### ValidatingAdmissionPolicy, not Kyverno

It runs in the API server and needs no new controller. The repository uses it already for the Jobs of the Service and for the WorkflowTemplates.

### Admit listed keys, do not deny some keys

A rule that only denies `spec.templates` leaves `podSpecPatch`, `volumes`, `serviceAccountName` and any new Argo field open. The rule admits a `spec` that holds `workflowTemplateRef` and, optionally, `arguments`. The key count of `workflowTemplateRef` also refuses `clusterScope`.

### Bind to the Service account only

The `matchConditions` entry limits the policy to `system:serviceaccount:devops:roadmap-service`. The CronWorkflows and persons keep their current rules, and `templateReferencing: Strict` applies to all submitters (ADR 0052).

### CREATE only

The Role has no `patch` or `update`, so the policy matches `CREATE`. A second create of the same name gets 409, and the sweep deletes a failed unit (ADR 0049).

### No test reads the manifest

Owner decisions of 2026-11-16 and 2026-11-25 say that no test reads a manifest and checks a value. The lint tools check the form, and an agent checks the live behavior after the release.

## Rejected alternatives

- Kyverno. Rejected: a new controller for one rule.
- A deny rule for `spec.templates` only. Rejected: it leaves other keys open.
- A rule for `workflowtemplates` in the Role. Rejected: the Service starts a template and does not change one.
