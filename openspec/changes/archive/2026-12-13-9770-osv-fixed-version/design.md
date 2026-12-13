# Design

## Decisions

- `_parse_osv_record` reads the fixed versions for each answer of OSV. A batch answer holds only the ids, so its records have no fixed version, and `devops research advisories` reads them from `get_vulnerability` as before.
- The merge runs only on the package query, after the last page, so a record on a later page joins its advisory. `devops research advisories` keeps one finding for each record, because its test equals the output of osv-scanner, which lists each id.
- Records are one advisory when the id or an alias of one record equals the id or an alias of another, directly or through other records. The OSV schema makes aliases symmetric and transitive.
- The merged record keeps the id, the summary and the URL of the first record of the answer. In the recorded answers of 2026-11-07, OSV gave the records in the order of their ids, so the GHSA record, which has a severity, came before the PYSEC record.
- The merged severity is the most severe known severity of the records, because a security reply must not show a lower risk than one database gives. `UNKNOWN` counts only when no record has a known severity.
- The merged fixed version lists the fixed versions of each record one time, in the order of the answer.
- The reply of `scan_osv` adds `Aliases: ...` to an advisory that has aliases. A model can then match a CVE id or the id of a merged record.

## Rejected alternatives

- **Merge in the reply of `scan_osv` only.** The cache of `OSVClient` and each other caller of `query_package` would keep the repeated records.
- **Merge in the batch path too.** The findings of `devops research advisories` would no longer equal the osv-scanner output, and #7551 changed the range reading of that path.
- **Use `scipy.cluster.hierarchy.DisjointSet`.** It adds 0.8 to 1.5 s of import to a tool call for a grouping of 10 lines.
- **Keep the severity of the first record.** A PYSEC record has no severity, and its GHSA alias has one.
