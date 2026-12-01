# Proposal: #8045

## Why

Custom code and several separate lists defined the form of a commit message and of a pull request title, and no hook checked a commit message (#8045). The owner decided on 2026-12-01: commit and pull request validation matches commitizen and the industry defaults where there is a gap, and the more custom code and brittle tests removed, the better.

## What Changes

- `[tool.commitizen]` of `pyproject.toml` names `cz_conventional_commits`. The first line has at most 72 characters (`--message-length-limit`).
- `.pre-commit-config.yaml` runs the upstream hooks `commitizen` (`commit-msg`) and `commitizen-branch` (`pre-push`), and one `pre-commit install` installs the `commit-msg` hook.
- The job `Semantic PR title` of `.github/workflows/pr-checks.yml` runs `cz check --message` on the title in place of `amannn/action-semantic-pull-request`. Its release check stays, and it now also refuses a type that `release-please-config.json` does not list (`bump`) for runtime code, so that the new types of commitizen cannot drop a release.
- The custom title rules and the custom body rules of a delivery go: `title_problems`, the scope label rule, `title_with_declared_scope`, the summary checks of a pull request title, `body_problems` and `open_body_problems`, with their callers in `devops pr create`, `devops pr edit`, `devops pr describe`, the readiness verdict, the open step, the stage job and the implement job.
- The rules of an issue title stay (intake, retitle, findings). The plan body form stays until #8039.
- The guards against a closing keyword in a model-written text stay: `build_body` refuses one.
- Generated titles and commit messages keep a first line of at most 72 characters.
- `.github/pull_request_template.md` holds a comment and `Closes #<issue>`.

Loosened rules, all allowed by the decision: any scope or none; the types `bump` and each default type of commitizen; `!` and `BREAKING CHANGE`; a title of up to 72 characters in place of a summary of up to 60; no rule of a placeholder, a cut mark or a repeated word in a pull request title; no rule of the text of a delivery body.

## Capabilities

### New Capabilities

- `commit-message-form`: the one form of a commit message and of a pull request title, and its checks.

### Modified Capabilities

- `pull-request-form`, `pr-merge-readiness`, `pr-title-labels`, `roadmap-retitle`, `roadmap-implement-job/pull-request`, `roadmap-stage/open`, `roadmap-stage/plan-text`, `roadmap-stage/round`.

## Impact

A new development dependency, `commitizen` 4.20.1. It needs `argcomplete` below 3.8, so the lock takes `argcomplete` 3.7.2. Each clone runs `uv run pre-commit install` again to get the `commit-msg` hook. The file `.github/workflows/pr-title.yml` of the repository template still refuses a scope outside its list and a summary over 60 characters until dan-petty/github-workflows#70 changes it; the ruleset does not require its check. One pull request.

## Feasibility

Confirmed with commitizen 4.20.1 on 2026-12-01:

- `cz check -m` accepts a first line of 72 characters and refuses 73 with the flag `--message-length-limit 72`.
- With the key `message_length_limit = 72` of `[tool.commitizen]` and no flag, `cz check` accepts 73 characters: its parser passes `message_length_limit: None`, and `Check.__init__` reads that value before the key. So the flag holds the limit.
- The upstream manifest gives `commitizen-branch` the range `$PRE_COMMIT_FROM_REF..$PRE_COMMIT_TO_REF`. After a rebase, that range of a push starts at the old tip of the remote branch and holds the squash commits of `main`, so the hook takes the range from `origin/main`.
- `release-please-config.json` sets `bump-minor-pre-major`, so a breaking change before 1.0.0 raises the minor version.
- Each of the titles of the last 200 merged pull requests passes the pattern and the limit.

## Existing Tool Considered

commitizen (MIT): `cz check` and its pre-commit hooks. It replaces `amannn/action-semantic-pull-request` and the custom title and body rules. commitizen gives no function that returns the type and the scope of a title, so `roadmap/commit_title.py` keeps that parse.
