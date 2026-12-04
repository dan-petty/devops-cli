# security-finding-identity Specification

## Purpose

The file and the line that a security finding keeps. The fingerprint that tells two findings of one rule apart. Together they let `devops scan report` and its SARIF keep one result for each file.

## ADDED Requirements

### Requirement: Trivy misconfiguration keeps its file and its start line

`parse_trivy_json` SHALL set the location of a misconfiguration to the target and the start line of `CauseMetadata.StartLine`. It SHALL set the target alone when Trivy gives no start line.

#### Scenario: One rule in two files

- **WHEN** A Trivy JSON payload holds a `KSV-0020` misconfiguration at `a.yaml` with `CauseMetadata.StartLine` 12. It holds the same rule at `b.yaml` with `CauseMetadata.StartLine` 30.
- **THEN** `parse_trivy_json` returns two findings, whose locations are `a.yaml:12` and `b.yaml:30`.

#### Scenario: A misconfiguration with no start line

- **WHEN** A Trivy JSON payload holds a result at `Dockerfile` whose misconfiguration holds no `CauseMetadata`.
- **THEN** `parse_trivy_json` returns a finding whose location is the target alone.

### Requirement: The fingerprint keeps the path of a logical location

`compute_fingerprint_v2` SHALL include the path of a finding in its fingerprint when the finding has a logical location and a path.

#### Scenario: One logical location in two paths

- **WHEN** `compute_fingerprint_v2` runs twice with one tool, one rule and one logical location, and a different path each time.
- **THEN** The two calls return different fingerprints.

#### Scenario: A finding with no path

- **WHEN** `compute_fingerprint_v2` runs with one tool, one rule, one logical location and no path.
- **THEN** The fingerprint hashes the tool, the rule and the logical location, and no path.

### Requirement: Deduplicate keeps one result for each file

`deduplicate` SHALL keep every finding whose path differs, even when the rule is the same.

#### Scenario: Two files fail one rule

- **WHEN** The findings hold two results of one rule from two paths, with the fingerprints that `compute_fingerprint_v2` gives them.
- **THEN** `deduplicate` returns two findings.

### Requirement: The scan report keeps one result for each file

`devops scan report` SHALL keep one `trivy-config` result for each file that fails a rule.

#### Scenario: Two files fail one rule

- **WHEN** A `trivy-config` payload holds one misconfiguration of one rule in each of two files. Each has a start line. The findings go through normalization and deduplication.
- **THEN** Two findings remain, and their paths differ.

### Requirement: The SARIF fingerprint key names its version

The SARIF of a scan report SHALL write each fingerprint under the key `devopsCli/v3`.

#### Scenario: A scan report writes SARIF

- **WHEN** A scan report writes its SARIF.
- **THEN** Each result holds its fingerprint under `devopsCli/v3`.
