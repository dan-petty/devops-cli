# Design

## Decisions

- **The event file of GitHub Actions.** GitHub writes it for each run and names it in `GITHUB_EVENT_PATH`. In a reusable workflow, it holds the event of the caller. The build needs no token, no request and no workflow input.
- **The setting comes first.** An owner can write a better text for the site than the one of the repository.

## Rejected alternatives

- **A `zensical.toml` in each repository.** It copies a text that GitHub already holds, and the two texts can become different.
- **An input of the shared workflow and an option of the command.** They need two pull requests and a release for the same text.
