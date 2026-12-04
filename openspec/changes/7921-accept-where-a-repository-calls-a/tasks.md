# Tasks

## 1. The project profile holds the breaking-change fact

Kind: behavior. Reads: `src/devops_cli/project/profile.py`, `tests/project/test_profile.py`. Changes: `src/devops_cli/project/profile.py`, `tests/project/test_profile.py`.

- [ ] 1.1 Write three cases in `tests/project/test_profile.py`: a repository with no project file, whose `profile.pull_request.refuse_breaking` is false and whose `sources` holds no `pull_request.refuse_breaking`; a project file that sets `[pull_request] refuse_breaking = true`, whose value is true and whose source is the project file; and a project file that sets `[pull_request] refuse_breaking_everywhere = true`, whose `resolve_profile` raises `ConfigurationError` that names the file. The first two cases fail on the base, where `ProjectProfile` holds no `pull_request` field.
  - Verification: `$ uv run devops ci test tests/project/test_profile.py` fails on the base
- [ ] 1.2 In `src/devops_cli/project/profile.py`, add `PullRequestProfile` with `extra="forbid"` and the field `refuse_breaking: bool = False`, add the field `pull_request: PullRequestProfile` with its default to `ProjectProfile`, and name the new class in `__all__`.
  - Verification: `$ uv run devops ci test tests/project/test_profile.py` passes

## 2. The plan body check and builder take the refusal

Kind: behavior. Reads: `src/devops_cli/roadmap/pull_form.py`, `tests/roadmap/test_roadmap_pull_form.py`. Changes: `src/devops_cli/roadmap/pull_form.py`, `tests/roadmap/test_roadmap_pull_form.py`.

- [ ] 2.1 Write four cases in `tests/roadmap/test_roadmap_pull_form.py`: `plan_body_problems` of a plan body for issue 7921 that holds `BREAKING CHANGE` returns no `form_body_breaking` text; the same call with `refuse_breaking=True` returns that text; `build_plan_body` with a `why` that holds `BREAKING CHANGE` returns a body that holds it; and the same call with `refuse_breaking=True` raises `ValidationError` that names the text. The cases of the argument fail on the base, where the function takes no such argument.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_pull_form.py` fails on the base
- [ ] 2.2 In `src/devops_cli/roadmap/pull_form.py`, take `refuse_breaking: bool = False` as a keyword argument of `plan_body_problems` and of `build_plan_body`, name `form_body_breaking` only when it is true, and pass it from the builder to the check.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_pull_form.py` passes

## 3. The stage body builder takes the refusal

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_change.py`, `tests/roadmap/stage/test_roadmap_stage_plan_check.py`. Changes: `src/devops_cli/roadmap/stage/stage_change.py`, `tests/roadmap/stage/test_roadmap_stage_plan_check.py`.

- [ ] 3.1 Write two cases in `tests/roadmap/stage/test_roadmap_stage_plan_check.py`: `pull_request_body` of a text that holds `BREAKING CHANGE` returns a body that holds it; and the same call with `refuse_breaking=True` raises `ValidationError` that names `form_body_breaking`. Add a third case that builds the plan's own `StageProposal` and asserts that `content_problems` returns no problem for it. The second case fails on the base, which refuses the words through the line `if "BREAKING CHANGE" in body:`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_plan_check.py` fails on the base
- [ ] 3.2 In `src/devops_cli/roadmap/stage/stage_change.py`, take `refuse_breaking: bool = False` as a keyword argument of `pull_request_body` and pass it to `build_plan_body`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_plan_check.py` passes
- [ ] 3.3 Run `uv run devops roadmap eval stage --replay` on the base and after the change, and state the score before and after in the pull request body, because the group changes a module of the gates of the stage job.
  - Verification: `$ uv run devops roadmap eval stage --replay`

## 4. The plan body of the stage job takes the refusal of the clone

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_candidate.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `tests/roadmap/stage/test_roadmap_stage_publish.py`, `tests/github/test_github_app_identity.py`. Changes: `src/devops_cli/roadmap/stage/stage_candidate.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `tests/roadmap/stage/test_roadmap_stage_publish.py`.

- [ ] 4.1 Write two cases in `tests/roadmap/stage/test_roadmap_stage_publish.py`: a publish of a plan whose clone holds a project file that sets `[pull_request] refuse_breaking = true` and whose candidate holds `BREAKING CHANGE` builds no body, and the same publish of a clone with no project file publishes the text of the candidate. The first case fails on the base, which refuses the words in both clones.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_publish.py` fails on the base
- [ ] 4.2 In `src/devops_cli/roadmap/stage/stage_candidate.py`, take `refuse_breaking: bool = False` on `plan_texts` and on `_body`, and pass it to `pull_request_body`; in `src/devops_cli/roadmap/stage/stage_job_phases.py`, pass `refuse_breaking=resolve_profile(source).profile.pull_request.refuse_breaking` at the call of `plan_texts` in `Publish.change`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_publish.py` passes

## 5. The plan recheck judges a body with the refusal of the clone

Kind: behavior. Reads: `src/devops_cli/roadmap/plan_recheck.py`, `tests/roadmap/test_roadmap_plan_recheck.py`. Changes: `src/devops_cli/roadmap/plan_recheck.py`, `tests/roadmap/test_roadmap_plan_recheck.py`.

- [ ] 5.1 Write two cases in `tests/roadmap/test_roadmap_plan_recheck.py`: a recheck of a folder of a clone that holds a project file with `[pull_request] refuse_breaking = true`, whose candidate holds `BREAKING CHANGE`, reports a refusal of the gate `candidate`; and a recheck of the same folder in a clone with no project file reports no such refusal. The first case fails on the base, which reports the refusal in both clones.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_recheck.py` fails on the base
- [ ] 5.2 In `src/devops_cli/roadmap/plan_recheck.py`, pass `refuse_breaking=resolve_profile(shared.source).profile.pull_request.refuse_breaking` at the call of `plan_texts` in `_stage_refusals`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_recheck.py` passes

## 6. devops pr create takes the fact of the target repository

Kind: behavior. Reads: `src/devops_cli/commands/pr.py`, `src/devops_cli/roadmap/pull_form.py`, `tests/commands/test_pr_form_check.py`. Changes: `src/devops_cli/commands/pr.py`, `tests/commands/test_pr_form_check.py`, `.devops/project.toml`, `docs/commands/pr.md`.

- [ ] 6.1 Write four cases in `tests/commands/test_pr_form_check.py`: with `--repo example/roadmap` and a project file seeded at the base ref that sets the fact, a plan body that holds `BREAKING CHANGE` exits 1 and stderr names `form_body_breaking`; the same command with no seeded project file sends the create request with the body; with `--base legacy` where only the default branch holds the file, the command sends the create request; and a `--dry-run` in a temporary checkout that holds a project file with the fact exits 1 with the text. The first and the fourth case fail on the base, which refuses the words in every repository.
  - Verification: `$ uv run devops ci test tests/commands/test_pr_form_check.py` fails on the base
- [ ] 6.2 In `src/devops_cli/commands/pr.py`, read `pull_request.refuse_breaking` of `resolve_profile(_checkout())` when `--repo` is absent, and of the project file at `base` through the store when it names a repository, pass it to `plan_body_problems` in `_plan_body_checked`, and stop the command with exit 1 and the error when the file does not read.
  - Verification: `$ uv run devops ci test tests/commands/test_pr_form_check.py` passes
- [ ] 6.3 Add `[pull_request]` with `refuse_breaking = true` to `.devops/project.toml`, so this repository keeps the rule of its own plan bodies, and keep the module green.
  - Verification: `$ uv run devops ci test tests/commands/test_pr_form_check.py` passes
- [ ] 6.4 Say in the docstring of `create_pr` that the command refuses a breaking change only where the project profile of the target repository asks for it, and run `uv run devops docs generate`.
  - Verification: `$ uv run devops docs generate`

## 7. The documents say where the rule holds

Kind: other. Reads: `docs/roadmap/stage.md`, `CONTEXT.md`. Changes: `docs/roadmap/stage.md`, `CONTEXT.md`.

- [ ] 7.1 Say in `docs/roadmap/stage.md` that the stage job builds the plan body with the fact `pull_request.refuse_breaking` of the project profile of its clone, and in `CONTEXT.md` that the project profile holds the pull request rules that a repository asks for.
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r 48c61c51cbc6bb7d2b74d2c1533ee660617d4127..HEAD).
- #8301: the mark `!` of a pull request title, which commitizen checks (#8045).
