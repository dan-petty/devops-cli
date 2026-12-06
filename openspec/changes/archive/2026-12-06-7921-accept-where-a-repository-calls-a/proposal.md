# Proposal

## Why

Issue #7921: `plan_body_problems` of `src/devops_cli/roadmap/pull_form.py` refuses the words `BREAKING CHANGE` in the body of a plan pull request of every repository, and its message says that before 1.0.0 nothing is a breaking change. That rule is a custom rule of devops-cli, and it disagrees with the project. `CONTRIBUTING.md:207` marks a breaking change with a `!` or a `BREAKING CHANGE:` footer, and before `1.0.0` the footer raises the minor version (`bump-minor-pre-major` of `release-please-config.json:6`). `openspec/specs/commit-message-form/spec.md:10` allows a `!` and a `BREAKING CHANGE` footer, and commitizen checks each pull request title and each commit message with the defaults of the industry. So a repository that writes the breaking change of a workflow input cannot open the plan pull request that its own release rules ask for (dan-petty/github-workflows#40).

## What Changes

- `plan_body_problems` refuses no `BREAKING CHANGE` text, so a plan body accepts it in every repository.
- The message `form_body_breaking` of `src/devops_cli/lang/en/messages.py:1921` goes with the rule.
- No project profile fact, no option and no new check is added. The title part of the issue is already done: commitizen checks each pull request title (#8045, #8301), so `pull_form.py` holds no title rule.
- The change carries a spec delta, because a refused text of a command message is observable behavior. It adds one requirement to `pull-request-form`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pull-request-form`: The plan form accepts a breaking change

## Impact

- Code: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/lang/en/messages.py`
- Tests: `tests/roadmap/test_roadmap_pull_form.py`
- No document, manifest or workflow changes.

## Feasibility

- The rule is one `if` of one module: `grep -n "BREAKING" src/devops_cli/roadmap/pull_form.py` printed `232:    if "BREAKING CHANGE" in body:` and `233:        problems.append(texts.form_body_breaking)`. The body check has one production caller, `devops pr create` (`src/devops_cli/commands/pr.py`), and the builder has two: `plan_body_problems` at `src/devops_cli/roadmap/pull_form.py:334` and `pull_request_body` at `src/devops_cli/roadmap/stage/stage_change.py`.
- The message has no other reader: `git grep -n form_body_breaking -- src tests .devops` printed only the rule and the message, so no test proves the rule today and no caller needs the message.
- The premise holds in the project documents: `CONTRIBUTING.md:207` says that a `!` after the type or the scope, or a `BREAKING CHANGE:` footer, marks a breaking change, and that before `1.0.0` it raises the minor version. `openspec/specs/commit-message-form/spec.md:10` says that a `!` and a `BREAKING CHANGE` footer SHALL be allowed.
- The first checks against the real system are these. `uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py` fails on the base, where the rule names `form_body_breaking` for the two new cases. `git grep -n -e form_body_breaking -e refuse_breaking -- src tests .devops` prints no line after the change.
- The check of the plan form runs only where the base branch of the target repository holds `openspec/config.yaml` (`repository_uses_openspec(store, ref=base)` at `src/devops_cli/commands/pr.py`). The rule goes from that check in every such repository, as the owner direction of 2026-12-01 in #8045 asks.

## Existing Tool Considered

commitizen (`[tool.commitizen]`, `pyproject.toml:173`) checks each pull request title and each commit message with the types, the optional `!` and the optional `BREAKING CHANGE` footer of the industry defaults. release-please gives a breaking change before `1.0.0` a minor version (`bump-minor-pre-major`). No open tool refuses a breaking change in a pull request body, and commitlint covers no body. The change builds no tool: it deletes a custom check. It removes 2 lines of `src/devops_cli/roadmap/pull_form.py` and 3 lines of `src/devops_cli/lang/en/messages.py`, so its cost is about 100 tokens to keep and fix a year, and no elapsed time beyond the pull request.

## Dependencies

No open plan creates a path that this change needs.
