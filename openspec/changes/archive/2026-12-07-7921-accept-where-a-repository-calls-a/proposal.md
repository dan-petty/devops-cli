# Proposal: #7921 a plan body accepts a breaking change

## Why

`plan_body_problems` of `src/devops_cli/roadmap/pull_form.py` refuses a plan body that holds the words `BREAKING CHANGE`, in each repository that has `openspec/config.yaml`, and `build_plan_body` of the stage job uses the same rule. Its message says that before 1.0.0 nothing is a breaking change. The project says the opposite: `CONTRIBUTING.md` and the requirement of `commit-message-form` allow a `!` and a `BREAKING CHANGE` footer, and `bump-minor-pre-major` in `release-please-config.json` gives such a change a minor version before 1.0.0.

The first plan of this item (#8329) kept the rule behind a profile fact `pull_request.refuse_breaking`. The owner direction of 2026-12-01 in #8045 replaced it: match commitizen and the industry defaults, and use best practice where there is a gap. Commitizen allows the mark, so no repository keeps the body rule, and devops-cli does not keep it either.

## What Changes

- Delete the check `if "BREAKING CHANGE" in body:` of `plan_body_problems`, and the message `form_body_breaking` of `src/devops_cli/lang/en/messages.py`.
- Add no profile fact, no option and no new check. The profile table `pull_request`, the keyword arguments of `plan_body_problems`, `build_plan_body`, `pull_request_body` and `plan_texts`, the read of the fact in `devops pr create` and in the stage job, and the `[pull_request]` table of `.devops/project.toml` of the first plan are not built.

## Capabilities

`pull-request-form` gains the requirement that a plan body with a breaking change mark passes the check and the builder. No capability is new or removed.

## Impact

`src/devops_cli/roadmap/pull_form.py` and `src/devops_cli/lang/en/messages.py`. The title of a pull request keeps no check of devops-cli: commitizen checks it (#8066), and a title takes a `!`. A plan body with `BREAKING CHANGE:` now reaches the squash commit, which release-please reads for the minor bump.

## Feasibility

- `grep -n "BREAKING" src/devops_cli/roadmap/pull_form.py` printed two lines on the base (`232` and `233`), and printed none after the change.
- `uv run pytest tests/roadmap/test_roadmap_pull_form.py` fails on the base with the text of `form_body_breaking`, and passes after the change.
- `git grep -n form_body_breaking -- src tests` printed only the message and the check, so no test or other module reads the message.
- The living specs of `pull-request-form` hold no requirement that refuses the words, so the change adds a requirement and removes none.

## Existing Tool Considered

commitizen (`[tool.commitizen]` in `pyproject.toml`) checks each title and commit message and allows the mark. release-please gives a breaking change a minor version before 1.0.0 with `bump-minor-pre-major`. The change builds no tool and deletes one line of the check and one message, about 500 tokens and 30 minutes.

## Dependencies

#8301, the mark `!` of a title, closed because commitizen holds it.
