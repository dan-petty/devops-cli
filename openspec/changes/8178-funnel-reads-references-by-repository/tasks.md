# Tasks

## 1. The funnel reads the pull requests of the repository of the item

Kind: behavior.

- [x] 1.1 In `tests/roadmap/test_job_funnel.py`, add tests of `read_repo_funnel_items` over `GitHubApiFake`: a reference from a pull request of another repository, the same reference when the repository of the item holds a pull request with that number, and references from a plan and a delivery pull request of the repository of the item
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_funnel.py -k reference` fails before the fix on the two tests of a reference from another repository
- [x] 1.2 In `read_repo_funnel_items` of `src/devops_cli/roadmap/job_funnel.py`, remove each `cross-referenced` event whose source is not in the repository that GitHub names for the item
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_funnel.py` passes
- [x] 1.3 In `tests/commands/test_roadmap_eval_funnel.py`, give each issue and each source of a reference the `repository_url` that GitHub gives, with no change of the expected report
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_funnel.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
