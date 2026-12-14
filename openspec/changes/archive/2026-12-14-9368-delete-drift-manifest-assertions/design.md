# Design: Delete manifest assertions of the drift test (#9368)

## Decisions

- Remove the entire manifest-reading test function and clean up unused imports with Ruff.
- Rely on `kubeconform`, `argo-lint`, and `kube-linter` for manifest validation.
