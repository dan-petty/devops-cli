# Design: #5011

## Architecture

- `.pint.hcl` configures `parser { relaxed = ["k8s/devops/monitoring/prometheus-rules-values\\.yaml"] }` so `pint` reads the nested `serverFiles.devops_cli_alerting_rules.yml.groups` directly without extracting a temporary YAML file. No `prometheus` block is declared, keeping lint strictly offline.
- `.pre-commit-config.yaml` defines a `repo: local` `pint` hook in `stages: [manual]` with `language: unsupported`, `entry: pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml`, `pass_filenames: false`, and `files: ^(k8s/devops/monitoring/prometheus-rules-values\.yaml|\.pint\.hcl)$`. `make lint` and `Static Analysis` both invoke `pre-commit run --all-files --hook-stage manual`.
- `.devcontainer/Dockerfile` exports `/usr/local/bin/pint` in `devtools-bin`, and `.github/workflows/ci.yml` includes `pint` in the `devtools-commands` step so CI runner hosts put the pinned `pint` binary on `PATH`.
