# Tasks

## 1. The two lines (documents)

- [x] 1.1 Replace `devops ci fail-to-pass` with `devops test fail-to-pass` in `agent-instructions` and the scenario command in `tag-gateway-budgets` with `uv run devops docs check`.
  - Verification: `$ ! git grep -n "devops ci" -- openspec/specs`
- [x] 1.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8868-name-the-command-that-replaced-devops-ci --strict`
