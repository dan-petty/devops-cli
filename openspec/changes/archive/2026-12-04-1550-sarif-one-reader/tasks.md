# Tasks

## 1. One SARIF reader

Kind: behavior.

- [x] 1.1 Add the tests of URI decoding, `uriBaseId` chains and loops, malformed `file` URIs, the fix and `helpUri` of a result, and the writer escapes to `tests/security/test_sarif_ingestion.py`, and the test of a canary document with two runs to `tests/security/test_review_canary.py`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_sarif_ingestion.py tests/security/test_review_canary.py tests/security/test_sarif_fuzzing.py`
- [x] 1.2 Decode and resolve each location URI in `from_sarif`, skip a result whose `file` URI names no local path, read `fixes[0].description` and `helpUri`, add `findings_from_sarif`, percent-encode each path in `to_sarif`, and read the canary through `from_sarif`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_sarif_ingestion.py tests/security/test_review_canary.py tests/security/test_sarif_fuzzing.py tests/security/test_sarif_emission.py`

## 2. Ruff and golangci-lint read SARIF through the one reader

Kind: behavior.

- [x] 2.1 Add the tests of Ruff paths relative to the tree, percent-encoded Ruff URIs, the text of a Ruff finding, review admission of a Ruff finding, and the outcome of an output that is not SARIF to `tests/security/test_review_ruff_mypy_evidence.py` and `tests/security/test_golangci_lint_scanner.py`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_review_ruff_mypy_evidence.py tests/security/test_golangci_lint_scanner.py`
- [x] 2.2 Read Ruff and golangci-lint output through `findings_from_sarif`, keep the tree in `RuffScanner`, return `[]` only for an empty output, delete `parse_ruff_sarif` and its helpers, and parse scanner output with one `json.loads` in `base.py`.
  - Verification: `$ uv run pytest -n 4 tests/security tests/review tests/ai/review/test_review_admission.py tests/ai/test_review_session_store.py tests/commands/test_scan_outcomes_and_gating.py`

## 3. Recordings

Kind: data.

- [x] 3.1 Add Trivy, zizmor, kube-linter, Ruff and golangci-lint to the recorder with their trees, record them into a scratch directory, copy the runs of Trivy, zizmor, kube-linter and Ruff into `tests/fixtures/scanner_runs/runs_with_findings.json`, describe them in the docstring of `tests/support/fakes/scanners.py`, and add the contract test that parses each recorded run as one JSON document.
  - Verification: `$ uv run pytest -n 4 tests/security/test_scanner_contract.py tests/security/test_scanner_recording_route.py tests/security/test_review_ruff_mypy_evidence.py`

## Workflow follow-up

- #8532 records the golangci-lint run with findings on a host with a Go toolchain: the recorder holds its command and its tree.
- #8416 removes the stale `S110` of the `security/base.py` entry of `[tool.ruff.lint.per-file-ignores]`.
- #8530 keeps the whole scanner path that holds a space in the display `Finding`.

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
