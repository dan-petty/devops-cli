# Proposal: #4883

## Why
`enable_k8s_cmd` in `src/devops_cli/commands/tls.py` validates `--context` with `validate_k8s_name`, which allows only RFC 1123 names and rejects valid kubeconfig context names such as EKS ARNs (`arn:aws:eks:us-east-1:123456789012:cluster/prod`). Other Kubernetes commands validate context names with `validate_k8s_context_name`. Closes #4883.

## What Changes
- Import `validate_k8s_context_name` in `src/devops_cli/commands/tls.py` and call `validate_k8s_context_name(context)` instead of `validate_k8s_name(context, "context")` inside `enable_k8s_cmd`.
- Keep `validate_k8s_name(ns, "namespace", namespace=True)` unchanged for namespace arguments.
- Add tests in `tests/commands/test_tls_cmd.py` verifying EKS ARN acceptance, validator parity, shell metacharacter refusal, namespace RFC 1123 rejection, and `kubectl` argv forwarding.

## Capabilities
- `tls-enable-k8s-context` (added): require `devops tls enable-k8s` to accept valid kubeconfig context names via `validate_k8s_context_name`.

## Impact
- `devops tls enable-k8s --context` accepts EKS ARN, GKE, and user-account context names while continuing to reject shell metacharacters and invalid namespaces.
- Rollback: `git revert`.

## Feasibility
- Verified at `src/devops_cli/commands/tls.py:28,450`: `enable_k8s_cmd` calls `validate_k8s_name(context, "context")` before dry-run and subprocess dispatch, while `validate_k8s_context_name` already exists in `src/devops_cli/core/validation.py`.

## Existing Tool Considered
- Uses the in-repo validator `validate_k8s_context_name` (`src/devops_cli/core/validation.py`); no external package validates kubeconfig context forms while rejecting shell metacharacters. Cost to swap one import and call is trivial (<1k tokens).
