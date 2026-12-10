# Tasks

## 1. Plain-word queries

Kind: behavior. Changes: `src/devops_cli/roadmap/references/queries.py`, `tests/roadmap/references/test_reference_queries.py`.

- [x] 1.1 Tests: `rule_queries` of a PromQL span, `git fetch --prune` and `devops roadmap pause --until <UTC time>` give words only, a span with `IS NOT NULL` gives no operator word, and `merged_queries` gives a model query with search syntax the same form. They fail first: the base keeps `( ) < > { } [ ] = ! ~ |`, `--` flags and the words `AND`, `OR` and `NOT`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/references/test_reference_queries.py`
- [x] 1.2 `_plain` keeps the words of `[\w./-]+` removes the `-` at the start of each word, and drops the words `AND`, `OR` and `NOT` in each case. The module docstring tells the new form.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/references/test_reference_queries.py tests/roadmap/references/test_reference_step.py`

## 2. The reason of a refused search

Kind: behavior. Changes: `src/devops_cli/github/error_classifier.py`, `src/devops_cli/roadmap/references/step.py`, `tests/github/test_github_errors.py`, `tests/roadmap/references/test_reference_step.py`.

- [x] 2.1 Tests: a 422 with errors of the code `invalid` gives a `GitHubOperationError` whose message names each `errors[].message`, at most 256 characters of reason, and the warning of `_ask` holds `GitHubOperationError`, `HTTP 422` and GitHub's message for an error of the code `custom` and of the code `invalid`. They fail first: the base logs only the class name, and its message names only the fields.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_errors.py tests/roadmap/references/test_reference_step.py`
- [x] 2.2 `_reason` of the classifier adds each message that gidgethub leaves out, and `_ask` logs the class and the message of the error.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_errors.py tests/github/test_github_contract.py tests/roadmap/references`

## 3. Documents

Kind: other.

- [x] 3.1 The delta of `roadmap-alternatives/search` and `docs/roadmap/alternatives.md` state the query form and the warning of a failed search.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Validate the change and each spec.
  - Verification: `$ openspec validate --all --strict`

## Workflow follow-up

- Pending an agent: after the merge, when the release that holds this change runs in Deployment `roadmap-service` of namespace `devops` (if the rate limit of Renovate holds back the Argo CD tag, start a run of CronJob `renovate` with `kubectl -n devops create job renovate-9274 --from=cronjob/renovate`), wait 24 h. Then run the PromQL queries `sum(increase(devops_cli_github_requests_total{job="roadmap-service",resource="code_search",row="alternatives",status="422"}[24h]))` and `sum(increase(devops_cli_brain_references_total{provider="github-code",result="failed"}[24h]))`. Post in one comment on #9274 the image tag and the two values: the first is less than 1, and the second is 5 or less.
- Pending an agent: 7 d after the release runs in Deployment `roadmap-service`, run the PromQL query `sum(increase(devops_cli_brain_references_total{provider="github-code",result="hit"}[7d])) / sum(increase(devops_cli_brain_references_total{provider="github-code",result=~"hit|empty"}[7d]))` and the LogQL query `sum(count_over_time({namespace="devops",container="service"} |= "failed at github-code" |= "GitHubOperationError" !~ "HTTP [0-9]{3}" [7d]))`. Post in one comment on #9274 the two values: the first is 0.9 or more, and the second is 0. If a warning line holds `422`, put its logged reason in the same comment.
- Pending a person: merge the pull request and the release pull request of release-please.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
