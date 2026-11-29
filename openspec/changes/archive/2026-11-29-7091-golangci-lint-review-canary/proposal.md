# Proposal: #7091

## Why

`CONST_CANARY_TOOLS` in `src/devops_cli/config/constants.py` and `tests/fixtures/review_canary/recorded_outputs.json` cover semgrep, ruff, bandit, mypy, kube-linter, and pluto, but omit `golangci-lint` (#7091). Go reviews run `golangci-lint` v2 (`2.15.0` in the devtools image) without a recorded canary gate or fixture.

## What Changes

- Add `"golangci-lint"` to `CONST_CANARY_TOOLS`, `CONST_CANARY_TOOL_TO_ANALYZER`, and `CONST_CANARY_EXPECTED_RESULTS` in `src/devops_cli/config/constants.py`, along with minimal Go module and source canary constants (`CONST_CANARY_GOLANGCI_LINT_GOMOD`, `CONST_CANARY_GOLANGCI_LINT_SOURCE`).
- Extend `src/devops_cli/review/canary.py` to materialize the Go canary tree (`go.mod`, `canary.go`, and `.golangci.yml` from `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG`), build `build_canary_request("golangci-lint", workdir)` with Go build and lint cache writable directories and `GOPROXY=off` / `GOTOOLCHAIN=local`, hash `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` in `_default_ruleset_digest`, and parse `golangci-lint` v2 SARIF output via a shared SARIF `(ruleId, startLine)` helper.
- Wire `"golangci-lint"` into `_ensure_tool_canaries` in `src/devops_cli/ai/review/pipeline.py` when Go files are scanned.
- Record the genuine `golangci-lint` `2.15.0` SARIF output in `tests/fixtures/review_canary/recorded_outputs.json`.
- Add unit tests in `tests/security/test_review_canary.py` and `tests/security/test_review_pipeline_go.py`.
- This change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `review-golangci-lint`: add canary tool registration, Go fixture materialization, SARIF canary parsing, and canary gate verification for `golangci-lint` v2.

## Impact

- `src/devops_cli/config/constants.py`
- `src/devops_cli/review/canary.py`
- `src/devops_cli/ai/review/pipeline.py`
- `tests/fixtures/review_canary/recorded_outputs.json`
- `tests/security/test_review_canary.py`
- `tests/security/test_review_pipeline_go.py`

## Feasibility

- Confirmed `golangci-lint --version` in the container is `2.15.0`.
- Confirmed `src/devops_cli/config/constants.py:5941-5964` omits `"golangci-lint"` from `CONST_CANARY_TOOLS`, `CONST_CANARY_TOOL_TO_ANALYZER`, and `CONST_CANARY_EXPECTED_RESULTS`.
- Confirmed `golangci-lint run --output.sarif.path=stdout --show-stats=false --config .golangci.yml --default=none --enable govet canary.go` with `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` produces valid SARIF 2.1.0 JSON on stdout with `ruleId: "govet"` and `startLine: 6` on the minimal `fmt.Sprintf("%s", count)` canary fixture.

## Existing Tool Considered

`golangci-lint` v2.15.0 (`https://github.com/golangci/golangci-lint`, GPL-3.0 external CLI in devtools, already in use) runs the Go analysis and produces SARIF 2.1.0 output. No external tool provides the project's canary fixture and expected `(rule, line)` gate; reusing the existing `_parse_sarif_canary` logic in `src/devops_cli/review/canary.py` adds minimal code (~1,500 tokens, under 1 hour) and deletes no module.
