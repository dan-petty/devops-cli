# Proposal

## Why

`devops scan report` keeps one `trivy-config` result for each rule, not one for each file (#7875). A `trivy config` run of this clone covered two manifests. Each manifest fails 7 misconfigurations. The run gave 14 misconfigurations in 2 files, and the report kept 6 results with 8 collapsed findings. `parse_trivy_json` writes the location of a misconfiguration as `<target>:<rule id>`, so the normalizer reads the rule id as a symbol and gives the finding no line. The logical-location branch of `compute_fingerprint_v2` hashes the tool, the rule and the symbol, and never the path. Each result of one rule then has one fingerprint, and `deduplicate` keeps the first.

The `Security Scan` step of CI uploads the same collapsed results, so code scanning shows one `Trivy-config` alert for each rule. An ignore entry or a fix can remove the finding from one file. The alert of that rule then moves to the next file that holds it.

## What Changes

- `src/devops_cli/security/trivy.py` sets the location of a misconfiguration to the target and `CauseMetadata.StartLine`. It sets the target alone when Trivy gives no start line. The rule id stays in the title.
- `src/devops_cli/review/fingerprint.py` hashes the path in the logical-location branch of `compute_fingerprint_v2` when the finding has one. One logical location in two paths then gives two fingerprints.
- `src/devops_cli/config/constants.py` names the fingerprint algorithm `devopsCli/v3`, and the pinned fingerprints and the SARIF snapshot follow the new algorithm.
- `tests/security/test_trivy_misconfiguration_locations.py` pins the location of a misconfiguration of each file. It also pins the path from the parser to `deduplicate`.

The change to the key `devopsCli/v3` re-keys the code-scanning alerts of every scanner. `design.md` states the cost.

## Capabilities

### New Capabilities

- `security-finding-identity`: Trivy misconfiguration keeps its file and its start line, The fingerprint keeps the path of a logical location, Deduplicate keeps one result for each file, The scan report keeps one result for each file, The SARIF fingerprint key names its version

### Modified Capabilities

- None.

## Impact

- Code: `src/devops_cli/security/trivy.py`, `src/devops_cli/review/fingerprint.py`, `src/devops_cli/config/constants.py`
- Tests: `tests/security/test_trivy_misconfiguration_locations.py`, `tests/security/test_finding_fingerprints.py`, `tests/security/__snapshots__/test_sarif_emission.ambr`

## Feasibility

- The premise holds. The files `src/devops_cli/security/trivy.py` and `src/devops_cli/review/fingerprint.py` exist in the staging commit. They hold the code of the cause.
- The run of 2026-12-03 read the JSON that `trivy config --format json --quiet --severity MEDIUM,HIGH,CRITICAL /tmp/trivy-probe/k8s` wrote for two manifests that fail 7 misconfigurations each. `parse_trivy_json` gave 14 findings, and the report kept 6 of them: the run printed `target a.yaml misconfigurations 7`, `target b.yaml misconfigurations 7`, `parsed 14`, `kept 6 collapsed 8`. Every kept location named `a.yaml`, so each alert of a rule sits on the first file that holds it.
- The same payload with the location of each misconfiguration set to the target and the start line gave `kept 14 collapsed 0` and `kept targets ['a.yaml', 'b.yaml']`.
- `compute_fingerprint_v2` gave one fingerprint for one logical location in two paths: the run printed `same fingerprint: True fa8e9f5b8b4d`.
- The first checks of the implementation against the real system: `trivy config --format json --quiet k8s/` on the clone, then `uv run devops scan report --scanner trivy-config --json` on the same tree, where the number of `trivy-config` results matches the number of misconfigurations of the JSON. Then `uv run devops scan report --scanner trivy-config --sarif /tmp/scan.sarif` on the same tree, where the number of SARIF results of one rule matches the number of files that fail that rule.

## Existing Tool Considered

Trivy (https://github.com/aquasecurity/trivy, Apache-2.0, maintained, last activity 2026-12-03) is the tool that the issue names, and the repository already runs it. The alternatives check of 2026-12-03 gives it the verdict `in-use`. Its JSON gives the target file of each misconfiguration and `CauseMetadata.StartLine` when a line exists, so the tool already gives one result for each file. The change reads those fields and builds no new tool: the collapse happens in `src/devops_cli/review/fingerprint.py` and `src/devops_cli/security/normalization.py`, and the change corrects that code.

## Dependencies

- None. The change needs no path that the plan of an open issue creates.
