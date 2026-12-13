# Proposal: #9770

## Why

#9770: the MCP tool `security_intel_package` tells a model that each advisory has no fixed version, and it lists some advisories two times. The tool calls `scan_osv`, which calls `OSVClient.query_package`. That path parses each record with `_parse_osv_record`, which never sets `fixed_version`. The record path of `get_vulnerability` reads the fixed versions with `_osv_affected`. OSV also gives an advisory one time for each database that publishes it, such as `GHSA-jjg7-2v4v-x38h` and `PYSEC-2024-60` for `idna`, and the reply showed each record.

## What Changes

- `_parse_osv_record` takes the ecosystem and sets `fixed_version` from `_osv_affected`, the parser that `get_vulnerability` already uses. Only the `fixed` events of the `ECOSYSTEM` and `SEMVER` ranges of the queried package count. A `GIT` range names commit hashes, so it gives no version.
- The package query merges the records whose ids and aliases meet, directly or through other records of the answer. The merged record is the first record of the answer, with the other ids as aliases, the most severe known severity and each fixed version of the records.
- The reply of `scan_osv` names the aliases of each advisory, so the ids of the merged records stay in the reply.
- The batch path of `devops research advisories` keeps one finding for each record, as osv-scanner does. Its batch answer holds only ids, so its records still get the fixed version from `get_vulnerability`.
- The new spec `osv-package-lookup` holds the rules.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `osv-package-lookup`: the fixed versions and the merge of the alias records of the OSV package query that `security_intel_package` uses.

### Modified Capabilities

None.

## Impact

- `src/devops_cli/security/vulnerability_lookup.py`, `src/devops_cli/ai/tools/builtin_tools.py`, `tests/security/test_vulnerability_lookup.py`, `tests/security/test_builtin_tools.py`.
- The tool `security_intel_package` and the review tool `scan_osv` give the fixed versions and one line for each advisory.
- No new request: the query reads the same pages of `/v1/query`.
- #7551 (merged) changed the range reading of `devops research advisories` in `src/devops_cli/research/`. This change does not touch that path, and the research tests pass with no change.

## Feasibility

- The issue gives the probe of 2026-12-13 (v0.342.1): each record of `security_intel_package` said "Fixed: None", and some records repeated under an alias.
- In `src/devops_cli/security/vulnerability_lookup.py` of main (`c72e66be5`), `_parse_osv_record` built `VulnerabilityRecord` with no `fixed_version`, and `get_vulnerability` set it from `_osv_affected`.
- The recorded OSV answers of `tests/fixtures/research/advisories/osv/vulns/` show the pairs: `GHSA-jjg7-2v4v-x38h` has the aliases `CVE-2024-3651` and `PYSEC-2024-60`, and `PYSEC-2024-60` has `CVE-2024-3651` and `GHSA-jjg7-2v4v-x38h`.
- The OSV schema (https://ossf.github.io/osv-schema/) says that a `fixed` event "Fixes a vulnerability", that a `GIT` range holds "full-length Git commit hashes", and that aliases are "symmetric" and "transitive".

## Existing Tool Considered

- The fixed versions use `_osv_affected`, the parser of the same module that `get_vulnerability` uses. The change writes no new parser of OSV ranges.
- For the merge, `scipy.cluster.hierarchy.DisjointSet` of scipy 1.18.1, a runtime dependency, groups the records. Its import of numpy and `scipy.cluster` took 0.8 to 1.5 s in the devcontainer, and each new process of a tool call pays it. The grouping in `_merge_aliased_records` is 10 lines: about 5 thousand tokens and 10 minutes to build.
- osv-scanner groups the records of a lock file by alias, but it does not answer a query for one package name and version.
