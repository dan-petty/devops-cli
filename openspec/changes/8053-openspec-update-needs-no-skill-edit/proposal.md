# Proposal: #8053

## Why

`devops openspec check` compares the committed skills with the output of `openspec update --force`, and first requires the version of `package-lock.json` (#8053). A release of OpenSpec that writes other skill text fails the Renovate pull request until a person writes the skills again. Renovate runs no upgrade task.

## What Changes

- The gate starts no `openspec --version` run and no `openspec update` run. The findings `version` and `skills` are gone.
- `devops openspec regenerate` stays, with its version guard, now in `openspec/skills.py`. No other code reads that guard.
- The pull request notes of OpenSpec in `.github/renovate.json` are gone.
- The hook `openspec-gate` runs for files under `openspec/` only.
- Deleted code: `skill_drift`, `missing_skill_trees`, `generated_files`, the four skill messages, `CONST_OPENSPEC_GENERATED_GLOBS` and the skill writer of the test fake.

## Capabilities

### Modified Capabilities

- `openspec-check`: The gate compares no version and no generated skill.
- `openspec-regenerate`: The version guard serves `regenerate` only.

## Impact

- An update of OpenSpec needs no edit under `src/`, `tests/` or the skill folders.
- A committed skill can stay at the text of an older release. A person runs `devops openspec regenerate` to take the new text.
- A hand edit of a generated skill, or a skill of a wider profile, no longer fails a check.
- `devops openspec check` with an `openspec` older than the pin runs its checks with that binary. CI runs `npm ci` first, so it takes the pin.

This change fits one pull request.

## Feasibility

On the base, `check_openspec` calls `version_finding` and `skill_drift`. A test that gives the gate a skill of another release fails on the base with a `skills` finding. #6216 and #5102 changed the committed skills with an update of OpenSpec. The failed checks of #6485 came from `validate --strict` and from a test record that held the old version, not from the skill comparison. `openspec validate` stays, so an update that refuses a change folder still fails.

## Existing Tool Considered

npm installs the version of `package-lock.json`, and `openspec update` writes the skills. The change deletes our copy of both checks and builds nothing.
