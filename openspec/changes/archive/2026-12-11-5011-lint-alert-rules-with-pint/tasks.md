# Tasks: #5011

- [x] 1.1 Add `.pint.hcl` with relaxed parser matching `k8s/devops/monitoring/prometheus-rules-values.yaml` and no `prometheus` block.
- [x] 1.2 Add `repo: local` manual hook `pint` to `.pre-commit-config.yaml`.
- [x] 1.3 Add `/usr/local/bin/pint` to `devtools-bin` in `.devcontainer/Dockerfile` and `pint` to `commands` in `.github/workflows/ci.yml`.
- [x] 1.4 Verify `pint` hook passes on valid rules, fails on a broken `expr` and on a failing stub `pint`, and passes `actionlint`, `zizmor`, workflow contract tests, and `openspec archive`.
