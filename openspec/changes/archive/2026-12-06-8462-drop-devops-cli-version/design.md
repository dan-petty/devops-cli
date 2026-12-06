# Design

## Decisions
- Remove `Path("argo-workflows", "workflowtemplate-version.yaml")` from `POST_HELM_BY_STACK["infra"]` while keeping `Path("object-store")`.
- Move the generic missing-CRD post-Helm skip/fail unit tests in `tests/commands/k8s/test_k8s.py` to `--stack llm` (`monitoring.coreos.com`, `servicemonitor.yaml`), which already supports `ServiceMonitor` in the cluster fake.
- Record the removal in `## Status History` of ADR 0008 and ADR 0040 without modifying their bodies (`test_adr_records.py` hashes accepted bodies).

## Rejected alternatives
- Moving `workflowtemplate-version.yaml` into `k8s/devops` (#7141): superseded by `devops-cli-noop` (#7871).
- Keeping `workflowtemplate-version.yaml` in `POST_HELM_BY_STACK["infra"]` as optional: hides missing-manifest errors in `_tree_paths` instead of dropping the obsolete path.
