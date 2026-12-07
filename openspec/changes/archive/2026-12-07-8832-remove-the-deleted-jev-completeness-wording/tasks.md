# Tasks

## 1. The two lines (documents)

- [x] 1.1 Remove the diff-cap wording from the docstring of `context_window` and from the Purpose of `jev-limits`.
  - Verification: `$ ! git grep -n -i completeness -- src/devops_cli/ai/jev.py openspec/specs/jev-limits/spec.md`
- [x] 1.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8832-remove-the-deleted-jev-completeness-wording --strict`
