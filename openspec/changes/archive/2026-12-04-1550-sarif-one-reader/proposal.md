# Proposal: #1550

## Why

No Ruff finding gets into a review (#1550). Ruff 0.17.6 writes each `artifactLocation.uri` as an absolute, percent-encoded `file` URI, such as `file:///<tree>/sub%20dir/b%2520.py`. `parse_ruff_sarif` in `src/devops_cli/security/ruff.py` copied the URI into the location of the finding with no change. Review admission (`review/location.validate_location`) reads `file:///...` as a relative path that no file of the commit has, so it rejected each Ruff finding as `path-not-in-commit`.

Three SARIF readers existed: `security/sarif.from_sarif`, `security/ruff.parse_ruff_sarif` and `review/canary._parse_sarif_canary`. `GolangciLintScanner.parse_output` called `from_sarif`, but it returned no findings for a document that was not SARIF, so a bad document read as a clean scan. `base._parse_json_or_ndjson` guessed between JSON and NDJSON and caught `Exception` two times, but no scanner writes NDJSON.

## What Changes

- `from_sarif` is the one SARIF reader. It resolves the `uriBaseId` chain of a location through the `originalUriBaseIds` of its run and stops at a loop. It decodes a `file` URI with `Path.from_uri` and any other URI with `urllib.parse.unquote`, and a relative URI stays relative. It skips only a result whose URI is malformed or whose `file` URI names no local path, such as `file://host/x`, and logs a warning that names it. It reads `result.fixes[0].description` into the new field `NormalizedFinding.fix_description` and `rule.helpUri` into `references`.
- `to_sarif` percent-encodes the path of each location with `urllib.parse.quote(path, safe="/")`, so `from_sarif` reads the path back.
- The new helper `findings_from_sarif` reads a SARIF document through `from_sarif` and makes the display findings. `RuffScanner` and `GolangciLintScanner` read their output through it. `parse_ruff_sarif` and its two helpers go.
- `RuffScanner` keeps the scanned tree and makes each path relative to it with `base.relativize_scan_path`. The description of a Ruff finding is its message. Its fix is the fix that Ruff offers, else `See <helpUri>`, else empty.
- Ruff and golangci-lint give a scan that ran with no findings only for an empty output. Any other output that is not a SARIF 2.1.0 object raises `SarifError`, and the scan fails.
- The SARIF canary of Ruff and golangci-lint reads the `(rule, line)` pairs of every run through `from_sarif`.
- `base._parse_json_or_ndjson` becomes `_parse_json`: one `json.loads`, which catches only `json.JSONDecodeError`.
- The scanner recorder records a run with findings of Trivy, zizmor, kube-linter, Ruff and golangci-lint, over new trees in `tests/fixtures/scanner_runs/trees/`. The runs of Trivy, zizmor, kube-linter and Ruff are in `runs_with_findings.json`.
- The changes are observable in the findings of a scan and of a review, so the change has spec deltas. The change fits one pull request.

## Capabilities

### New Capabilities

- `sarif-ingestion`: how devops-cli reads a SARIF document into findings.

### Modified Capabilities

- `sarif-export`: the writer percent-encodes the path of each location.
- `scanner-adapters`: the Ruff and golangci-lint adapters read their SARIF through `from_sarif`, the paths and texts of a Ruff finding, the outcome of an output that is not SARIF, and one JSON document for each output.
- `scanner-recording`: the recordings of the five scanners, and the parse of each recorded run as one JSON document.

## Impact

- `src/devops_cli/security/sarif.py`, `normalization.py`, `ruff.py`, `golangci_lint.py` and `base.py`, and `src/devops_cli/review/canary.py`.
- `tests/support/scanner_recording.py`, the docstring of `tests/support/fakes/scanners.py`, `tests/fixtures/scanner_runs/runs_with_findings.json` and the new trees under `tests/fixtures/scanner_runs/trees/`.
- Ruff findings get into reviews with repo-relative paths. The description of a Ruff finding changes from `Ruff <rule>: <message>` to the message, and its fix changes from `Remediate <rule>. See <helpUri>` to the fix that Ruff offers, else `See <helpUri>`.
- A result with no `ruleId` gets the rule `ruff.unknown` in place of `RUFF`. The canary set can hold such a pair.
- The SARIF of `devops scan report --sarif` and of a review session escape `@`, `+`, `:` and a space in a path, such as `node_modules/%40types`.
- A path that holds a space loses its start in the display `Finding`, whose location validator reads the text as model output (#8530). This change does not fix that validator.
- After this change `security/base.py` has no `S110` hit, so the `S110` of its entry in `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml` is stale. #8401 edits `pyproject.toml` now, so this change leaves the entry, and #8416 removes it when it writes `# noqa` from the live hits. No test or script reads the entry.

## Feasibility

- A scratch run of Ruff 0.17.6 (`ruff check --output-format=sarif` on `a b.py`) gives `"uri": "file:///<scratch>/a%20b.py"`, a `fixes[0].description.text` of `Replace with \`None\`; initialize within function` for B006, and the `help.text` `Do not catch blind exception: \`{name}\`` for BLE001.
- `review/location.normalize_finding_path` on origin/main (`26990555a`) reads `file:///...` as a relative path: `Path("file:///x").is_absolute()` is `False`.
- Python 3.14: `Path.from_uri("file:///w/sub%20dir/b%2520.py")` gives `/w/sub dir/b%20.py`, and it raises `ValueError` for `file://host/x` and for `file:a.py`.
- `uv run devops ci fail-to-pass --base origin/main` gives 21 new tests that fail on origin/main and pass on the branch, in `tests/security/test_sarif_ingestion.py`, `test_review_ruff_mypy_evidence.py`, `test_golangci_lint_scanner.py` and `test_review_canary.py`. The admission test gives no admitted Ruff finding on origin/main.
- Each recorded run in `recorded_runs.json`, `runs_with_findings.json` and `kubeconform_verbose_run.json` parses with one `json.loads`, also the four new runs.

## Existing Tool Considered

The Python 3.14 standard library covers the URI work: `pathlib.Path.from_uri` (new in 3.13) and `urllib.parse` (`urlsplit`, `urljoin`, `unquote`, `quote`). The SARIF reader stays `security/sarif.from_sarif`, which the project has. `sarif-om` (the object model of the SARIF SDK) has had no release since 1.0.4 on 2019-10-05 and reads no URI, so it is not added. The change adds no dependency. It deletes `parse_ruff_sarif`, `_parse_sarif_result_to_finding` and `_extract_physical_location` of `ruff.py`, the reader body of `canary._parse_sarif_canary`, the `str` branch and the swallowed `SarifError` of `GolangciLintScanner.parse_output`, and the NDJSON guess of `base.py`.
