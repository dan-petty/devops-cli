# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the package query gives the fixed versions of the `ECOSYSTEM` ranges of the package and none of a `GIT` range or of another package; two records that share an alias give one record; a chain of aliases across two pages gives one record; the reply of `scan_osv` gives the fixed version and the aliases of each advisory one time.
  - Verification: `$ uv run pytest -q tests/security/test_vulnerability_lookup.py tests/security/test_builtin_tools.py`
- [x] 1.2 Read the fixed versions in `_parse_osv_record` with `_osv_affected`, merge the alias records in `_merge_aliased_records` after the last page of the package query, and add the aliases to the reply of `scan_osv`.
  - Verification: `$ uv run pytest -q tests/security/test_vulnerability_lookup.py tests/security/test_builtin_tools.py tests/research/test_advisories.py tests/commands/test_research_advisories.py tests/research/test_sweep.py`

## 2. Documents

- [x] 2.1 Add the spec `osv-package-lookup`, and generate the references again.
  - Verification: `$ uv run devops docs check`
