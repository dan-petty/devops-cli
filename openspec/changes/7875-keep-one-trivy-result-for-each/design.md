# Design

## Decisions

- **Keep the target and the start line in the location of a misconfiguration**: `parse_trivy_json` sets the location of a misconfiguration to the target and `CauseMetadata.StartLine` of the same result, as `target:line`. `split_location` in `src/devops_cli/security/normalization.py` reads `path:line` as a path and a line, and the run of 2026-12-03 gave 14 misconfigurations in two files, each of them keeping its file and its line. The rule id stays in the title, where `extract_rule_id` reads it.
- **Give a misconfiguration with no start line its target alone**: Trivy writes a misconfiguration without `CauseMetadata`, and `StartLine` 0 marks a line that no file holds. The location is then the target, which keeps the file of the finding.
- **Hash the path in the logical-location branch of `compute_fingerprint_v2`**: the branch hashed the tool, the rule and the symbol only, and the run of 2026-12-03 printed `same fingerprint: True fa8e9f5b8b4d` for one logical location in `a.yaml` and in `b.yaml`. The branch adds the path of the finding when it is not empty, so two files that fail one symbol give two fingerprints, and a finding with no path keeps its fingerprint.
- **Bump `CONST_SARIF_FINGERPRINT_KEY` to `devopsCli/v3`**: the algorithm change of the logical-location branch gives a new fingerprint, and `tests/security/test_finding_fingerprints.py::test_sarif_fingerprint_key_pinned` states the rule: an algorithm change bumps the key and updates the pins in the same commit. GitHub code scanning keys its alerts on the value of that key, so a new key names the new per-file alerts.
- **Change no code of `deduplicate`**: `src/devops_cli/security/normalization.py` drops a finding whose fingerprint is already seen, so one fingerprint for each file is enough. A run of the same payload with the location of each misconfiguration set to the target and the start line printed `kept 14 collapsed 0`.

## Rejected alternatives

- **Pass the symbol of the finding as `enclosing_symbol`**: `src/devops_cli/security/normalization.py` fills the symbol of a finding, and `compute_fingerprint_v2` hashes an enclosing symbol in another branch. That branch changes the fingerprint of each finding that has a symbol, and it reaches findings of other tools, so the change stays in the logical-location branch.
- **Hash the tool and the rule only**: that is the collapse of the issue, and it gave `kept 6 collapsed 8` for 14 misconfigurations in two files.
- **Keep the location as `target:rule id`**: the location gives no line, and two misconfigurations of one rule on one file collapse. The run of 2026-12-03 kept 6 of 14 results, each of them on `a.yaml`.
- **Write the location as `target:line:rule id`**: `split_location` in `src/devops_cli/security/normalization.py` reads a non-numeric suffix after the last colon as the symbol of the finding, and a third part would read as that symbol or take the line.

## Security

The change widens no scan and adds no credential. It keeps the file and the line of each Trivy misconfiguration, so the SARIF of the `Security Scan` step holds one result for each file that fails a rule, and code scanning shows one alert for each file instead of one alert for each rule.
