# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests for a header value and for a URL of another host in an extra argument
  - Verification: `$ uv run pytest tests/commands/test_gh_cmd.py -k "takes_a_header_value or extra_argument"`
- [x] 1.2 Apply the URL check to an extra argument only when it names a host
  - Verification: `$ uv run pytest tests/commands/test_gh_cmd.py -k "gh_api or non_github_host"`

## 2. Documents

- [x] 2.1 Add the scenarios to the spec `gh-api-agent-guard`
  - Verification: `$ uv run devops openspec validate --all --strict`
