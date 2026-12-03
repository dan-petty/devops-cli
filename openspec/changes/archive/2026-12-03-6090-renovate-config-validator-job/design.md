# Design

## Decisions

- Call `lint.yml` of the workflow library as a job. The call takes no input: the default locations of Renovate hold `.github/renovate.json`, and the file `.github/renovate/base.json` no longer exists in this repository.
- Pin the call at the commit of v0.8.9 with the tag in a comment. Renovate keeps the pin current.
- Give the job the same `if` as `test-shard`: no schedule run and no release pull request.
- Give the job `contents: read`. A called workflow cannot raise the permissions of its caller.
- Name the job `Workflows`, as `dan-petty/infra` does. The check shows as `Workflows / Lint`.
- Name the job in `docs/TESTING.md` as the proof of a Renovate config change. No local command exists, because the validator is not in the devtools image.

## Rejected alternatives

- A `devops ci` row: #8042 deletes the command.
- A pre-commit hook that runs `npx renovate`: the install path needs the network on each run, and ADR 0010 rejects it.
- A `renovate` package in `package.json`: the pin conflicts with the install path that ADR 0010 rejected.
