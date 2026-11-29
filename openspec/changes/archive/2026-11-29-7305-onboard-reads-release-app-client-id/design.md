# Design

## Decisions
- Read `RELEASE_APP_CLIENT_ID` via `_read_or_none(session, f"/repos/{template}/environments/{env_name}/variables/{variable}")` through the existing `GitHubSession` when `github.release_app_client_id` is absent, keeping ADR 0006 compliance and reporting `{variable} from {template}` in row 5's reason.
- Add `once_only: bool = False` on `PersonStep` and `include_once_only: bool = True` on `render_report`, preserving single-repository output while allowing `commands/repos.py` (`len(targets) > 1`) to emit `render_once_only_steps(reports)` once after the last report with waiting repository counts.
- Keep `RELEASE_APP_PRIVATE_KEY` as a once-only person step stating that one command serves each later repository, because GitHub never returns secret values.

## Rejected alternatives
- Reading `RELEASE_APP_CLIENT_ID` only from each target repository: leaves repositories that have not set it yet still prompting a person.
- Repeating once-only steps under every repository report in `--all`: misleads readers into running once-only setup per repository.
- Spawning `gh api`: violates ADR 0006 and AGENTS.md rule 7.
