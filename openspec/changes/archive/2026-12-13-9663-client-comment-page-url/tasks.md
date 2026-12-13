# Tasks

## 1. The client comment gives its page as its url (behavior)

- [x] 1.1 Write the failing tests `test_each_comment_of_an_issue_gives_its_page_as_its_url` and `test_an_issue_comment_with_no_page_gives_no_url` in `tests/github/test_github_client.py`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_client.py -k "page"`
- [x] 1.2 Add the field `html_url` and the read-only property `url` to the client `IssueComment`, and change its docstring.
  - Verification: `$ uv run pytest -n 4 tests/github`

## 2. The writer gives the page of the matched client comment (behavior)

- [x] 2.1 Write the failing test `test_a_write_over_a_client_comment_gives_the_page_of_the_matched_comment` in `tests/roadmap/stores/test_job_comment_writer.py`, with one case for each URL read of `write_job_comment`. Change the docstring of `test_a_state_comment_that_repeats_the_comment_of_another_login_writes_nothing`, which says that the client comment holds no URL.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_job_comment_writer.py -k client_comment`
- [x] 2.2 Change the 4 `getattr(..., "url", None)` reads of `write_job_comment` to direct `url` reads.
  - Verification: `$ uv run pytest -n 4 tests/github tests/roadmap/stores tests/roadmap/steps tests/roadmap/test_roadmap_incident.py`
- [x] 2.3 Confirm that `src/devops_cli/roadmap/stores/job_comments.py` holds no URL fallback.
  - Verification: `$ ! git grep -n -F '"url", None)' -- src/devops_cli/roadmap/stores/job_comments.py`
- [x] 2.4 Confirm that the changed source files pass mypy.
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/github/client.py src/devops_cli/roadmap/stores/job_comments.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
