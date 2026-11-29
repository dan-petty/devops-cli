# Design: Organization create route and MIT license in devops repos onboard

## Context

`create_row` in `src/devops_cli/github/onboard/settings_rows.py` creates missing repositories via `RouteWriter.rest("create-repository", "/user/repos", body)` when `--create` and `--visibility` are passed, and fails when `session.login.casefold() != options.repo.owner.casefold()`. Meanwhile, `ROUTES` in `routes.py` defines `Route("create-repository", 1, "POST", "/user/repos", ...)`, and `test_onboard_routes.py` guards against `/orgs/` routes that belong to OpenTofu.

## Goals / Non-Goals

- Goals:
  - Create repositories under organizations using `POST /orgs/{org}/repos` when `repo.owner` differs from `session.login`.
  - Send `license_template: "mit"` in new-repository creation requests (`POST /user/repos` and `POST /orgs/{org}/repos`), and never in `PATCH /repos/{repo}`.
  - Keep OpenTofu's organization settings routes (`/orgs/{org}`, teams, etc.) disallowed in `ROUTES`.
- Non-Goals:
  - Re-introducing `devops repos init` or App installation calls (`#6773` already covers onboarding and Apps already cover repositories).

## Decisions

- **Separate `create-org-repository` route**: Keep `create-repository` for `POST /user/repos` and add `create-org-repository` (`row=1`, `POST`, `/orgs/{org}/repos`, `RouteOwner.COMMAND`) so `RouteWriter` enforces exact path matching for each owner case and `planned_requests` renders `--dry-run` accurately.
- **Narrow OpenTofu exception in route-ownership test**: Refine `_OTHER_OWNERS["OpenTofu"]` from `r"^/orgs/"` to `r"^/orgs/(?!\{org\}/repos$)"` so `/orgs/{org}/repos` is explicitly permitted while any organization settings or team route still fails.

## Risks / Trade-offs

- Repositories created before onboarding that differ in settings use Row 2 (`PATCH /repos/{repo}`), which reads baseline settings; because `license_template` is added only in Row 1 (`create_row`), updates remain unaffected.
