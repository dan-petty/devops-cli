# Tasks

## 1. Classify refused comment writes as issues: write (behavior)

- [x] 1.1 Write failing tests in `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py` and `tests/roadmap/test_roadmap_return.py` for 401 login errors, 403 `Resource not accessible by integration` raising `GitHubScopeError` naming `issues: write`, and leaving Status unchanged on refusal.
  - Verification: `$ uv run devops ci test tests/roadmap/stores/test_roadmap_github_store_issue_writes.py tests/roadmap/test_roadmap_return.py`
- [x] 1.2 Pass `permission="issues: write"` from `comment` and `edit_comment` through `_write` and `_failure` using `is_gh_refused_by_token` in `src/devops_cli/roadmap/stores/github_store.py`, and pass all tests.
  - Verification: `$ uv run devops ci test tests/roadmap/stores/test_roadmap_github_store_issue_writes.py tests/roadmap/test_roadmap_return.py`

## 2. Quality gates and docs (documents)

- [x] 2.1 Archive `3707-return-comment-error-classification` and run affected tests plus static CI gates.
  - Verification: `$ uv run devops ci --check --only lint,format,typecheck,openspec,test-tree,docs,security`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
