# Design

## Decisions

- **Group key and kind mapping:** Group filtered proposal rows by `(command_path, proposal_class)`. Use `FindingKind.DOCS` when `proposal_class == ProposalClass.HELP_CANDIDATE` and `FindingKind.FEAT` otherwise. Set `job="usage-errors"`, `check=proposal_class.value`, and `key=command_path or "devops"`.
- **Running-CLI command check:** Use `command_for_path` from `devops_cli.core.usage_hints` to skip rows whose `command_path` no longer resolves in the running CLI (such as removed subcommand paths). Keep `""` valid because root `devops` exists, while classifying `devops ci`, `devops pr wait`, and `devops gh pr wait` via `by_design` hints in `usage_hints.yaml`.
- **Safe issue bodies:** Format each `FindingEntry` from `row.kind`, `row.command_path`, `row.name` (preserving `<value>` as literal), `row.suggestion`, `row.count`, `row.distinct_days`, `row.callers`, and `row.proposal_class` without unmasked argument values.
- **Standalone CronWorkflow, WorkflowTemplate, and NetworkPolicy:** Use a dedicated `workflowtemplate-roadmap-usage-errors.yaml` (`app.kubernetes.io/component: roadmap-usage-errors`) referenced by daily `cronworkflow-roadmap-usage-errors.yaml` so `networkpolicy-roadmap-usage-errors.yaml` grants TCP 3100 egress to `logging` only to usage-errors step pods and `admissionpolicy.yaml` blocks Service Jobs from claiming that component label.

## Rejected alternatives

- Reusing `workflowtemplate-roadmap-docs` directly: that template runs per repository across `service.repos` with label `app.kubernetes.io/component: roadmap-docs`, which would expose Loki egress to unrelated docs jobs.
- Writing a new GitHub issue deduplicator: rejected because `reconcile_finding_issues` already implements fingerprint matching, cap enforcement, body updates, and two-miss closes.
