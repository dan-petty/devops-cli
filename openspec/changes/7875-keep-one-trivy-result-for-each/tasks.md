# Tasks

## 1. Trivy misconfiguration keeps its file and its start line

Kind: behavior. Reads: `tests/security/test_secops.py`, `tests/ai/review/test_pipeline.py`, `tests/security/test_review_tool_runs.py`, `tests/security/test_scanner_tool_executor.py`, `tests/security/test_trivy_config_ignore.py`. Changes: `src/devops_cli/security/trivy.py`, `tests/security/test_trivy_misconfiguration_locations.py` (new).

New lines: `tests/security/test_trivy_misconfiguration_locations.py` 60

- [ ] 1.1 Write `tests/security/test_trivy_misconfiguration_locations.py` with the case of a payload that holds two results of one misconfiguration rule, at `a.yaml` with `CauseMetadata.StartLine` 12 and at `b.yaml` with `CauseMetadata.StartLine` 30, whose findings hold two locations; the case of a misconfiguration with `CauseMetadata.StartLine` 12 at `app.yaml`, whose location is `app.yaml:12`; and the case of a misconfiguration with no `CauseMetadata` at `Dockerfile`, whose location is `Dockerfile`. Each case calls `parse_trivy_json`, and the cases of the two files and of the start line fail on the base, where the location is the target and the rule id.
  - Verification: `$ uv run devops ci test tests/security/test_trivy_misconfiguration_locations.py` fails on the base
- [ ] 1.2 In `parse_trivy_json` of `src/devops_cli/security/trivy.py`, read `CauseMetadata.StartLine` of each misconfiguration and set the location to `<target>:<start line>` when Trivy gives a line above 0, and to the target alone when it gives none, and keep the rule id in the title.
  - Verification: `$ uv run devops ci test tests/security/test_trivy_misconfiguration_locations.py tests/security/test_secops.py` passes

## 2. The fingerprint keeps the path of a logical location

Kind: behavior. Reads: `tests/ai/review/test_review_admission.py`, `tests/security/test_sarif_emission.py`. Changes: `src/devops_cli/review/fingerprint.py`, `src/devops_cli/config/constants.py`, `tests/security/test_finding_fingerprints.py`, `tests/security/__snapshots__/test_sarif_emission.ambr`.

- [ ] 2.1 Write the failing cases in `tests/security/test_finding_fingerprints.py`: one case gives `compute_fingerprint_v2` one tool, one rule and one logical location with the path `a.yaml`, then with the path `b.yaml`, and compares the two fingerprints; one case gives it a logical location and no path; and the pinned key of the case of `CONST_SARIF_FINGERPRINT_KEY` becomes `devopsCli/v3`. The first case and the key fail on the base.
  - Verification: `$ uv run devops ci test tests/security/test_finding_fingerprints.py` fails on the base
- [ ] 2.2 In the logical-location branch of `compute_fingerprint_v2` in `src/devops_cli/review/fingerprint.py`, hash the path of the finding when it holds one, beside the tool, the rule and the logical location. Set `CONST_SARIF_FINGERPRINT_KEY` to `devopsCli/v3` in `src/devops_cli/config/constants.py`. Update the pinned fingerprints of `tests/security/test_finding_fingerprints.py` and the snapshot `tests/security/__snapshots__/test_sarif_emission.ambr` with the new algorithm and the new key.
  - Verification: `$ uv run devops ci test tests/security/test_finding_fingerprints.py tests/security/test_sarif_emission.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r e5ffb883c04677231395d9012af99b57a59d055b..HEAD).
