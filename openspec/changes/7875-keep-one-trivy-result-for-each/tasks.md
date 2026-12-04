# Tasks

## 1. Trivy misconfiguration keeps its file and its start line

Kind: behavior. Reads: `tests/security/test_secops.py`, `tests/ai/review/test_pipeline.py`, `tests/security/test_review_tool_runs.py`, `tests/security/test_scanner_tool_executor.py`, `tests/security/test_trivy_config_ignore.py`. Changes: `src/devops_cli/security/trivy.py`, `tests/security/test_trivy_misconfiguration_locations.py` (new).

New lines: `tests/security/test_trivy_misconfiguration_locations.py` 80

- [ ] 1.1 Write `tests/security/test_trivy_misconfiguration_locations.py` with a case for each location form. Each case calls `parse_trivy_json`. The cases of two files and of a start line fail on the base.
  - Case "two files": one rule at `a.yaml` with `StartLine` 12 and at `b.yaml` with `StartLine` 30 gives two findings with two locations.
  - Case "start line": `StartLine` 12 at `app.yaml` gives the location `app.yaml:12`.
  - Case "no line": no `CauseMetadata` at `Dockerfile` gives the location `Dockerfile`.
  - Verification: `$ uv run devops ci test tests/security/test_trivy_misconfiguration_locations.py` fails on the base
- [ ] 1.2 In `parse_trivy_json` of `src/devops_cli/security/trivy.py`, read `CauseMetadata.StartLine` of each misconfiguration. Set the location to `<target>:<start line>` when the line is above 0. Set it to the target alone when Trivy gives none. Keep the rule id in the title.
  - Verification: `$ uv run devops ci test tests/security/test_trivy_misconfiguration_locations.py tests/security/test_secops.py` passes
- [ ] 1.3 Add a case to `tests/security/test_trivy_misconfiguration_locations.py` that runs a payload of one rule in two files through `parse_trivy_json`, `normalize_results` and `deduplicate`. The case asserts two findings with two different paths.
  - Verification: `$ uv run devops ci test tests/security/test_trivy_misconfiguration_locations.py` passes

## 2. The fingerprint keeps the path of a logical location

Kind: behavior. Reads: `tests/ai/review/test_review_admission.py`, `tests/security/test_sarif_emission.py`. Changes: `src/devops_cli/review/fingerprint.py`, `src/devops_cli/config/constants.py`, `tests/security/test_finding_fingerprints.py`, `tests/security/__snapshots__/test_sarif_emission.ambr`.

- [ ] 2.1 Write the failing cases in `tests/security/test_finding_fingerprints.py`. Pin the new key and the two path cases.
  - Case "two paths": `compute_fingerprint_v2` with one tool, one rule, one logical location and the paths `a.yaml` and `b.yaml` gives two fingerprints.
  - Case "no path": a logical location and no path gives the fingerprint of the tool, the rule and the logical location.
  - Case "key": `CONST_SARIF_FINGERPRINT_KEY` is `devopsCli/v3`.
  - Verification: `$ uv run devops ci test tests/security/test_finding_fingerprints.py` fails on the base
- [ ] 2.2 In the logical-location branch of `compute_fingerprint_v2` in `src/devops_cli/review/fingerprint.py`, hash the path when the finding holds one. Set `CONST_SARIF_FINGERPRINT_KEY` to `devopsCli/v3` in `src/devops_cli/config/constants.py`. Update the pinned fingerprints and the snapshot `tests/security/__snapshots__/test_sarif_emission.ambr`.
  - Verification: `$ uv run devops ci test tests/security/test_finding_fingerprints.py tests/security/test_sarif_emission.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r e5ffb883c04677231395d9012af99b57a59d055b..HEAD).
