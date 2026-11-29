# Design

## Decisions
- Swap `validate_k8s_name(context, "context")` for `validate_k8s_context_name(context)` at `src/devops_cli/commands/tls.py:450` so `enable_k8s_cmd` accepts ARN, GKE, and user-account kubeconfig context names in both `--dry-run` and live paths while rejecting shell metacharacters.
- Keep `validate_k8s_name(ns, "namespace", namespace=True)` on each namespace unchanged so namespace rules remain RFC 1123 strict.

## Rejected alternatives
- Relaxing `validate_k8s_name` globally would weaken RFC 1123 enforcement on namespaces and other Kubernetes resource names.
- Duplicating a context validator inside `tls.py` violates single-source reuse of `validate_k8s_context_name`.
