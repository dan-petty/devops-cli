# Design

## Decisions
- **Runbook placement**: Store the verification guide at `docs/repos/gitea-remotes.md` beside `docs/repos/onboard.md`, so `devops docs check` treats it as a hand-written document in the repos topic directory.
- **No redundant pytest**: Rely on `devops docs check` and the `docs-check` pre-commit hook to keep commands accurate instead of adding document-content assertions.
- **Person-first secret boundary**: Document keyring unlock and `devops config set gitea.token` as an explicit owner prerequisite so agents run the nine live checks using the keyring without inspecting secret literals.

## Rejected alternatives
- **Separate `docs/runbooks/` folder or top-level file**: Rejected to follow the existing `docs/repos/` organization.
- **Mocking the keyring in offline pytest**: Rejected because offline tests already cover mocked transport/keyring paths under the no-external-network test floor.
