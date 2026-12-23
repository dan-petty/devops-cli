# Proposal: #11148

## Why
Some GitHub-hosted runners resolve `api.github.com` to `127.0.0.2` behind a local egress proxy. The `httpx2` client in devops-cli refuses loopback addresses by design (`src/devops_cli/http/egress.py`), so `devops roadmap renovate-artifacts` and `devops test durations` fail on those runners with `SSRFBlockedError`.

## What Changes
- Add `src/devops_cli/github/gh_api_session.py` with `GhApiSession`, which implements `rest()` and lazy `paginate()` through `run_gh(["api", ...])` and `parse_gh_include_output`.
- Use `GitHubClient(GhApiSession())` in `devops test durations` (`src/devops_cli/commands/test_cmd.py`).
- Default `GitHubRenovateArtifactsClient` (`src/devops_cli/roadmap/renovate_artifacts.py`) to `GhApiSession()`.
- Leave `src/devops_cli/http/egress.py` unchanged.
- Add tests in `tests/github/test_gh_api_session.py`, update `tests/core/test_test_durations.py` to serve `gh api` through `ProcessFake`, and add a default `gh api` test in `tests/roadmap/test_renovate_artifacts.py`.

## Capabilities
- `gh-api-session`: provide a `gh api` REST session for scheduled commands that run on hosted runners with an egress proxy.

## Impact
Both scheduled commands read GitHub API data (and `GitHubRenovateArtifactsClient` posts PR comments) through `gh api`, which honors `HTTPS_PROXY` on proxied runners. Filing a new `fix(deps)` issue via `intake_candidate` still uses `GitHubRoadmapStore` until that store gains a `gh api` transport.

## Feasibility
Confirmed against #11147 (`fix(ci): read the release pull request files with gh api`) and the existing `run_gh` and `parse_gh_include_output` helpers in `src/devops_cli/github/rate_limiter.py`.

## Existing Tool Considered
`gh` (`cli/cli`, MIT, already in use on every runner). Reusing `gh api` through `run_gh` follows #11144 and #11147 and keeps `egress.py` unchanged.
