# Tasks

## 1. `devops k8s check-deprecated` passes only when Pluto read an object and found nothing

Kind: behavior. Changes: `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/security/pluto.py`, `src/devops_cli/security/kubeconform.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_k8s_check_deprecated.py`, `tests/commands/k8s/test_k8s.py`, `tests/security/test_secops.py`.

- [x] 1.1 Write the failing tests of the command: no Pluto, an error of Pluto, a finding, a clean manifest and a target with no object
  - Verification: `$ uv run pytest -n 0 tests/commands/test_k8s_check_deprecated.py`
- [x] 1.2 Exit 1 on a finding and when the scan did not run, with its status and its reason
  - Verification: `$ uv run pytest -n 0 tests/commands/test_k8s_check_deprecated.py tests/commands/k8s/test_k8s.py -k "check or security_tools"`
- [x] 1.3 Look for a Kubernetes object after a run of Pluto with no finding
  - Verification: `$ uv run pytest -n 0 tests/security/test_secops.py -k pluto`

## 2. `devops scan report` claims no more than the scanners checked

Kind: behavior. Changes: `src/devops_cli/commands/scan.py`, `src/devops_cli/security/pipeline.py`, `src/devops_cli/security/osv_scanner.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_scan_outcomes_and_gating.py`, `tests/security/test_scan_report.py`, `tests/security/test_osv_scanner.py`, `tests/security/test_scanner_contract.py`.

- [x] 2.1 Write the failing tests: each scanner ran, one ran, only a coverage gap, none ran, a host with no scanner, and the JSON. Hold the text of `devops scan sarif` with a test
  - Verification: `$ uv run pytest -n 2 tests/commands/test_scan_outcomes_and_gating.py tests/security/test_scan_report.py`
- [x] 2.2 Name the scanners that ran, warn about each gap, and give the outcomes in the JSON
  - Verification: `$ uv run pytest -n 2 tests/commands/test_scan_outcomes_and_gating.py tests/security/test_scan_report.py tests/commands/test_scan.py`
- [x] 2.3 Write the failing test of a folder with no lock file, and give osv-scanner the status `not_applicable` for it
  - Verification: `$ uv run pytest -n 2 tests/commands/test_scan_outcomes_and_gating.py tests/security/test_osv_scanner.py tests/security/test_scanner_contract.py`

## 3. A review report with no finding says what the review left unchecked

Kind: behavior. Changes: `src/devops_cli/review/report.py`, `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/lang/en/messages.py`, `tests/review/test_report.py`, `tests/ai/review/test_review_static_analyzers.py`, `tests/ai/review/test_review_pipeline.py`, `tests/ai/review/test_review_report_summary.py`, `tests/ai/review/test_review_runner_executor.py`, `tests/ai/review/test_review_tool_sandbox.py`.

- [x] 3.1 Write the failing tests: the static scan is off, no analyzer ran, some ran, one failed on a file, a file was skipped, a host with no sandbox and a runner pod
  - Verification: `$ uv run pytest -n 2 tests/review/test_report.py tests/ai/review/test_review_tool_sandbox.py tests/ai/review/test_review_runner_executor.py`
- [x] 3.2 Give the gaps in `review.md`, in the findings line and in the summary table. Give the two tests of a clean report an analyzer that ran
  - Verification: `$ uv run pytest -n 2 tests/review/test_report.py tests/ai/review/test_review_pipeline.py tests/ai/review/test_review_report_summary.py`
- [x] 3.3 Write the failing test of a review that looked up no dependency and no network reference, and correct the texts of both sections
  - Verification: `$ uv run pytest -n 2 tests/review/test_report.py tests/ai/review/test_review_pipeline.py`
- [x] 3.4 Write the failing test of Kube-linter, Pluto and Trivy when none of them scans a file, and give each the worst state of its files
  - Verification: `$ uv run pytest -n 2 tests/ai/review/test_review_static_analyzers.py`

## 4. The documents

Kind: documentation. Changes: `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/ROUTINE_TASKS.md`, `docs/SELF_IMPROVEMENT.md`, `openspec/specs/review-coverage-gaps/spec.md`.

- [x] 4.1 Generate the command documents, and describe the results in the two guides and in the purpose of the spec
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
