# Design

## Decisions

- **Keep the target and the start line in the location of a misconfiguration**: `parse_trivy_json` sets the location to the target and `CauseMetadata.StartLine` of the same result, as `target:line`. `split_location` in `src/devops_cli/security/normalization.py` reads `path:line` as a path and a line. The run of 2026-12-03 gave 14 misconfigurations in two files, and each kept its file and its line. The rule id stays in the title, where `extract_rule_id` reads it.
- **Give a misconfiguration with no start line its target alone**: Trivy writes a misconfiguration without `CauseMetadata`. `StartLine` 0 marks a line that no file holds. The location is then the target, which keeps the file of the finding.
- **Group 1 alone fixes the Trivy symptom**: with the location `target:line` or `target`, the finding has a path and no symbol. `NormalizedFinding.fingerprint` then takes the file-region branch of `compute_fingerprint_v2` when the file is readable, or the path-only branch when it is not. Neither branch is the logical-location branch. Two files then give two fingerprints.
- **Hash the path in the logical-location branch of `compute_fingerprint_v2`**: group 2 is not needed for Trivy. It fixes the same collapse for any finding that has a symbol and a path, and criterion 3 of issue #7875 asks for it. The branch hashed the tool, the rule and the symbol only. The run of 2026-12-03 printed `same fingerprint: True fa8e9f5b8b4d` for one logical location in `a.yaml` and in `b.yaml`. The branch adds the path when it is not empty. A finding with no path keeps its fingerprint.
- **Bump `CONST_SARIF_FINGERPRINT_KEY` to `devopsCli/v3`**: the algorithm change gives new fingerprints, and `tests/security/test_finding_fingerprints.py::test_sarif_fingerprint_key_pinned` states the rule. An algorithm change bumps the key and updates the pins in the same commit. The key is the one that `src/devops_cli/security/sarif.py` writes for each finding of each scanner. The bump therefore gives a new key to every code-scanning alert, not only the Trivy alerts.
- **Name the cost of the bump**: GitHub code scanning matches an alert to its result by the fingerprint value under the key. A result that is under a new key opens as a new alert, and the alert under the old key closes. A dismissal of an old alert does not carry to the new alert, so each dismissed alert shows once more. Judge items that name an old alert stay open until the next scan reads the new alert. The pull request title names the change, and release-please writes it as a changelog line.
- **Change no code of `deduplicate`**: `src/devops_cli/security/normalization.py` drops a finding whose fingerprint is already seen, so one fingerprint for each file is enough. A test in group 1 pins this behavior from the parser to `deduplicate`.
- **Keep one result for each hit, not for each file**: a readable file that holds several hits of one rule on different lines keeps one result for each hit. The file-region branch hashes the window of each line. This is the correct result, because each hit is a separate defect. The scenario "one result for each file" means at least one result for each file that fails the rule.

## Rejected alternatives

- **Pass the symbol of the finding as `enclosing_symbol`**: `src/devops_cli/security/normalization.py` fills the symbol of a finding. `compute_fingerprint_v2` hashes an enclosing symbol in another branch. That branch changes the fingerprint of each finding that has a symbol and reaches findings of other tools. The change stays in the logical-location branch.
- **Hash the tool and the rule only**: that is the collapse of the issue. It gave `kept 6 collapsed 8` for 14 misconfigurations in two files.
- **Keep the location as `target:rule id`**: the location gives no line, and two misconfigurations of one rule on one file collapse. The run of 2026-12-03 kept 6 of 14 results, each on `a.yaml`.
- **Write the location as `target:line:rule id`**: `split_location` reads a non-numeric suffix after the last colon as the symbol of the finding. A third part would read as that symbol or take the line.
- **Keep the key `devopsCli/v2`**: this avoids the re-keying of every alert. It breaks the rule of `test_sarif_fingerprint_key_pinned`, and the new per-file Trivy alerts and the old per-rule alerts would share one key with different meanings.

## Security

The change widens no scan and adds no credential. It keeps the file and the line of each Trivy misconfiguration. The SARIF of the `Security Scan` step then holds one result for each file that fails a rule. Code scanning shows one alert for each file, not one alert for each rule.
