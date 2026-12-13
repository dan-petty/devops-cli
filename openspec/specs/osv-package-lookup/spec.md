# osv-package-lookup Specification

## Purpose

How the OSV package query (`OSVClient.query_package`) gives the fixed versions of each advisory and merges the records that OSV gives for one advisory under its aliases. It also states what the reply of `scan_osv`, which the MCP tool `security_intel_package` gives, shows for each advisory.

## Requirements

### Requirement: The package query gives the fixed versions
The OSV package query (`OSVClient.query_package`) SHALL give each record the `fixed` events of the `ECOSYSTEM` and `SEMVER` ranges that the record gives for the queried package and ecosystem, each one time, as its fixed version. A `GIT` range and the range of another package SHALL NOT give a fixed version.

#### Scenario: A record with a fixed event
- **WHEN** OSV answers the query of `idna` 3.6 with a record whose `ECOSYSTEM` ranges of `idna` have the `fixed` events `3.7` and `4.1`, whose `GIT` range has a commit hash, and whose range of another package has the `fixed` event `9.9`
- **THEN** the record has the fixed version `3.7, 4.1`

### Requirement: The package query merges the records of one advisory
The package query SHALL give one record for each group of records whose ids and aliases meet, directly or through other records of the answer, on each page. The record SHALL keep the id and the summary of the first record of the group. Its aliases SHALL be the other ids and aliases of the group. Its severity SHALL be the most severe known severity of the group. Its fixed version SHALL list the fixed versions of the group, each one time.

#### Scenario: Two records that share an alias
- **WHEN** OSV answers with `GHSA-jjg7-2v4v-x38h` (aliases `CVE-2024-3651` and `PYSEC-2024-60`, severity `MODERATE`, fixed `3.7`) and `PYSEC-2024-60` (aliases `CVE-2024-3651` and `GHSA-jjg7-2v4v-x38h`, no severity, fixed `3.7`)
- **THEN** the query gives one record `GHSA-jjg7-2v4v-x38h` with the aliases `CVE-2024-3651` and `PYSEC-2024-60`, the severity `MEDIUM` and the fixed version `3.7`

#### Scenario: A chain of aliases across pages
- **WHEN** the first page holds `OSV-A` (alias `CVE-1`), and the second page holds `OSV-C` and then `OSV-B` (aliases `CVE-1` and `OSV-C`)
- **THEN** the query gives one record `OSV-A` with the aliases `CVE-1`, `OSV-C` and `OSV-B`

### Requirement: The tool reply names the fixed version and the aliases
The reply of `scan_osv`, which the MCP tool `security_intel_package` gives, SHALL show for each advisory its id, its severity, its fixed version (`None` when it has none) and, when it has aliases, the aliases.

#### Scenario: An advisory that two databases publish
- **WHEN** OSV answers the query of `idna` 3.6 with `GHSA-jjg7-2v4v-x38h` and `PYSEC-2024-60`, which are aliases of each other and fix `3.7`
- **THEN** the reply has one line `- [GHSA-jjg7-2v4v-x38h] Severity: MEDIUM | Fixed: 3.7 | Aliases: CVE-2024-3651, PYSEC-2024-60`
