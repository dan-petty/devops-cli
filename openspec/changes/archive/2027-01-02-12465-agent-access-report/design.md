# Design

## Decisions

- **The report reads GitHub and no clone.** The approval of a change is a setting of GitHub, so a folder on disk cannot give it. One session reads the files too, so the report works for a repository that nobody cloned.
- **A rule that GitHub hides gives no finding.** `GET /repos/{owner}/{repo}/branches/{branch}` says whether classic protection is on, and only an administrator reads its settings. The report then says that the approval is unknown.
- **The severity comes from the join.** No approval is MEDIUM with a pull request and HIGH with a direct push. An agent whose token can write makes it HIGH, and an outsider who can start that agent makes it CRITICAL.
- **Two agent actions check the person by themselves.** claude-code-action and codex-action start only for people with write access, unless an input opens them to everyone. The report then gives a LOW finding. Versions of claude-code-action before 1.0.94 had a hole in this check, so the finding says to keep the action current.
- **A trigger that the workflow file accepts is LOW.** The report reads the comment `zizmor: ignore[dangerous-triggers]`, so the two scans do not disagree.
- **`pathspec` reads the patterns of CODEOWNERS.** Version 1.1.1 reads `docs/*` and `docs/` as GitHub documents them. `parse_codeowners` skips the three forms that GitHub refuses: `!`, `\#` and `[`.
- **The scans are arguments of the reader.** The command gives it `devops scan injection` and `devops scan workflows`. The tests give it small functions.

## Rejected alternatives

- **The `Code-Review` result of the readiness review** (`src/devops_cli/roadmap/project_review/readiness.py`). It reads the same rules, but asks only whether one approval is required for the whole repository. It reads neither the owner of a file nor the classic protection.
- **A scanner in the registry of `devops scan report`.** A scanner there reads a folder, and this report needs GitHub.
- **A check of what each agent setting allows.** Free tools do this (see the proposal).
