# Design

## Decisions

- **Reuse `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` for the canary `.golangci.yml`:** Materializing `.golangci.yml` from `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` and hashing it in `_default_ruleset_digest("golangci-lint")` ensures the canary tests the same v2 configuration used in real Go reviews (`src/devops_cli/security/golangci_lint.py:126`) and invalidates the canary cache whenever the review config changes.
- **Pass `--show-stats=false` in `_golangci_lint_canary_arguments`:** Running `golangci-lint run --output.sarif.path=stdout` without `--show-stats=false` appends summary text (`1 issues:\n* govet: 1`) after the JSON document on stdout, which breaks strict `json.loads` in `_load_json_dict`. Passing `--show-stats=false` yields pure SARIF 2.1.0 JSON on stdout.
- **Unify SARIF canary parsing:** Extract `_parse_sarif_canary` from `_parse_ruff_canary` in `src/devops_cli/review/canary.py` so both `ruff` and `golangci-lint` parse `runs[0].results` `(ruleId, startLine)` through one shared helper.
- **Pure `ToolRequest` construction:** `build_canary_request("golangci-lint", workdir)` configures writable `go-build` and `golangci-lint-cache` subdirectories and `GOPROXY=off` / `GOTOOLCHAIN=local` environment variables without spawning `go env`, so offline tests using `build_canary_request` never touch the process edge.

## Rejected alternatives

- **Use `sarif-om` or a new SARIF parser dependency:** Rejected because `src/devops_cli/review/canary.py:229-248` already parses SARIF 2.1.0 `runs[0].results` with the standard library `json` module; adding an external library for one tuple extraction duplicates existing parsing logic.
- **Record a `golangci-lint` 1.64.8 output comparison:** Rejected because the devtools image ships only `golangci-lint` `2.15.0` and the repository holds no recorded `1.64.8` output (`golangci-lint --version` output: `golangci-lint has version 2.15.0`).
- **Maintain a separate canary-only `.golangci.yml` constant:** Rejected because `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` (`src/devops_cli/config/constants.py:725-733`) already holds the exact v2 configuration that `GolangciLintScanner` uses in reviews.
