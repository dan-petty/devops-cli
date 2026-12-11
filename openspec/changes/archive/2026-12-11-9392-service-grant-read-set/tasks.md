# Tasks

## 1. The start check covers the read token of the resolve pod

Kind: behavior. Reads: `src/devops_cli/github/app_token.py`. Changes: `src/devops_cli/github/app_installation.py`, `tests/github/test_service_app_grant.py`, `docs/adr/0059-github-app-token-sets-and-write-guards.md`.

- [x] 1.1 Write the test first, and see it fail. `test_permission_sets_hold_eight_mappings_with_reader_set` expects `SERVICE_PERMISSION_SETS` to hold `ROW_TOKEN_PERMISSIONS` and the seven sets that the Service App mints, with `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` after the metrics set.
  - Verification: `$ uv run pytest -n 4 tests/github/test_service_app_grant.py`
- [x] 1.2 `SERVICE_PERMISSION_SETS` holds the read set, and its comment names the init container of the `roadmap-resolve` pod. ADR 0059 gets a `Status History` line for the read token.
  - Verification: `$ uv run pytest -n 4 tests/github/test_service_app_grant.py tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`

## 2. A cap with no room left stops resolve before the next repository

Kind: behavior. Changes: `src/devops_cli/commands/roadmap_jobs.py`, `tests/roadmap/test_roadmap_resolve.py`.

- [x] 2.1 Write the test first, and see it fail. `test_resolve_spend_cap_counts_the_spend_of_all_repos` expects the run to open and clone only the first of three repositories after its answer spends the cap, and to print the stop `spend_cap`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve.py`
- [x] 2.2 `resolve_cmd` sets `stopped="spend_cap"` on the result of a repository when the run has more items and another repository, and `cap.allows()` is false.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_resolve_answer.py`
- [x] 2.3 `test_resolve_spent_cap_with_no_next_work_names_no_stop` covers the condition of the guard. The answer of the last item spends the cap, and the run has no more items or no next repository. The test expects no stop in the plan. A removal of the condition makes the test fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve.py`

## 3. A test of the split limit over two repositories

Kind: other (test-only edit). Changes: `tests/roadmap/split/test_roadmap_split.py`.

- [x] 3.1 `test_split_limit_one_stops_after_the_first_item_of_the_first_repo` runs `roadmap split --plan --limit 1` with one due item in each of two repositories. It expects one planned item and no store of the second repository. The test passes on the base, because it adds coverage only.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`

## 4. Documents

Kind: other (documents). Changes: `docs/CLUSTER.md`.

- [x] 4.1 The section "Question resolver" of `docs/CLUSTER.md` has no sentence of more than 25 words that #8884 added, and no paragraph of more than six sentences.
  - Verification: `$ uv run devops docs check`

## Criteria

- Group 1: the start check of the Service compares the read set of the resolve pod with the installation grant, and a test proves it.
- Group 2: `devops roadmap resolve` lists and clones no repository after the cap has no room left, and a test proves it.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
