# Proposal: #7921 a plan body refuses a breaking change only where the repository asks

## Why

`plan_body_problems` of `src/devops_cli/roadmap/pull_form.py` refuses the words of a breaking change in a plan body of every repository, and its message says that before 1.0.0 nothing is a breaking change. That is a rule of devops-cli. Another repository writes the change of a workflow input that a caller must follow as a breaking change, and its release rules bump a minor version for it. The plan body check of that repository then refuses the body that its own release rules ask for.

## What Changes

- `ProjectProfile` gains the table `pull_request` with the fact `refuse_breaking`, false by default, which `.devops/project.toml` sets.
- `plan_body_problems` and `build_plan_body` take the fact, and name `form_body_breaking` only where it is true.
- `devops pr create` passes the fact of the target repository: the profile of the checkout, or `.devops/project.toml` of the base branch when `--repo` names another repository.
- The stage job builds its plan body, and the plan recheck judges one, with the fact of their clone.
- `.devops/project.toml` of this repository sets the fact, so devops-cli keeps its rule.

## Capabilities

`pull-request-form` takes the fact of the check, of the builder and of `devops pr create`. `project-profile` holds the fact. `roadmap-stage/plan-text` and `roadmap-plan-recheck` pass the fact of the clone. No capability is new, and no capability is removed.

## Impact

`src/devops_cli/project/profile.py`, `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/stage/stage_candidate.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/plan_recheck.py`, `.devops/project.toml`, `docs/commands/pr.md`, `docs/roadmap/stage.md` and `CONTEXT.md`. The title of a pull request keeps no check of devops-cli, and no message changes.

## Feasibility

- The probe line "The path `src/devops_cli/roadmap/pull_form.py` is a file of the staging commit." holds: `git ls-files src/devops_cli/roadmap/pull_form.py` printed `src/devops_cli/roadmap/pull_form.py`.
- The probe line "The path `AGENTS.md` is a file of the staging commit." holds: `git ls-files AGENTS.md` printed `AGENTS.md`.
- The probe line "The path `README.md` is a file of the staging commit." holds: `git ls-files README.md` printed `README.md`.
- The probe line "The path `pull_form.py` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/roadmap/pull_form.py`. No commit in the history deleted or renamed it." holds: `ls pull_form.py` printed `ls: cannot access 'pull_form.py': No such file or directory`.
- The probe line "The path `pull_request.refuse_breaking` is no file of the staging commit." holds: `grep -n "pull_request" src/devops_cli/project/profile.py` printed nothing, so the profile holds no such fact today.
- The refusal is one line of the module: `grep -n "BREAKING" src/devops_cli/roadmap/pull_form.py` printed `232:    if "BREAKING CHANGE" in body:` and `233:        problems.append(texts.form_body_breaking)`. The defect that the gate refuses is the line `if "BREAKING CHANGE" in body:`, which names the problem in every repository.
- The title part of the issue is not in the module: `grep -n "def title_problems\|def body_problems" src/devops_cli/roadmap/pull_form.py` printed nothing, and `.github/workflows/pr-title.yml` runs the reusable title workflow. The mark `!` of a title is #8301, so this change plans no title rule.
- The body check runs only where the base branch of the target repository holds `openspec/config.yaml`: `repository_uses_openspec(store, ref=base)` at `src/devops_cli/commands/pr.py:1378`. The `openspec/config.yaml` of dan-petty/github-workflows is not checked: the GitHub snapshot holds no file of that repository.
- The first checks against the real system are these. `uv run devops ci test tests/project/test_profile.py` fails on the base, where `ProjectProfile` holds no `pull_request` field. `uv run devops ci test tests/commands/test_pr_form_check.py` fails on the base, where a repository that sets the fact accepts the words. `uv run python -c 'from pathlib import Path; from devops_cli.project.profile import resolve_profile; print(resolve_profile(Path(".")).profile.pull_request)'` prints `refuse_breaking=True` in this checkout after the change.

## Existing Tool Considered

commitlint (`https://github.com/conventional-changelog/commitlint`, MIT, last activity 2026-12-03, maintained) reads one config per repository and accepts the mark by default, but it implements no pre-1.0.0 policy, refuses no body, and runs outside `devops pr create`. The change builds no tool: it adds one field of the project profile and two keyword arguments, about 40 lines of `src/`. Its cost is about 1,500 tokens to build, about 300 tokens a year to keep and fix, and about 2 hours of elapsed time. It deletes no internal code.

## Dependencies

No open plan creates a path that this change needs.
