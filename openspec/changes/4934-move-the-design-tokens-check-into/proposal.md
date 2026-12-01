# Proposal

## Why

The Design Tokens job of ci.yml tests its paths in a step, so it takes a runner on each push to a pull request, also when no design file changed (#4934). The account runs at most 20 hosted jobs at one time, so each idle job lengthens the queue of each pull request. #4653 solved the same problem for four other checks with the native paths filter.

## What Changes

- Create `.github/workflows/design-tokens.yml` with the job `design-tokens`, named `Design Tokens`, on `pull_request` with `on.pull_request.paths` equal to the current filter, with `.github/workflows/design-tokens.yml` in place of `.github/workflows/ci.yml`.
- Remove the job `design-tokens`, with its `dorny/paths-filter` step, its step conditions and `pull-requests: read`, from `.github/workflows/ci.yml`.
- Edit the section `The Design Tokens` of `docs/SDLC.md`, the rule of `Where a Check Runs` of `docs/SDLC.md`, and the CI bullet of `docs/DESIGN.md` so that they name the new workflow and its native filter.
- The change has no spec delta: every path is a workflow or a document, and the check refuses a spec delta for such paths. The job keeps its name, runner and limit.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Code: `.github/workflows/design-tokens.yml`, `.github/workflows/ci.yml`
- Documents: `docs/SDLC.md`, `docs/DESIGN.md`

## Feasibility

- Premise confirmed with `search_code` for `design-tokens` under `.github/workflows`: it showed the job at `.github/workflows/ci.yml:853:design-tokens:` and no other workflow file. Then `read_file` of `.github/workflows/ci.yml` lines 835 to 940 showed the step filter at `.github/workflows/ci.yml:868:uses: dorny/paths-filter`, with the filter list `design/**`, `package.json`, `package-lock.json`, `src/devops_cli/design/**`, `docs/assets/css/**`, `.github/labels.yml`, `Makefile` and `.github/workflows/ci.yml`. Each later step has an `if` on `steps.changes.outputs.design`. The job `if` tests `github.event_name == 'pull_request'` and the release branch.
- Probe lines: `The path `.github/workflows/design-tokens.yml` is no file of the staging commit. No commit in the history deleted or renamed it.` The workflow is therefore a file that the plan creates. `The path `.github/workflows/ci.yml` is a file of the staging commit.`
- The model for the move: `read_file` of `.github/workflows/image-pins.yml` shows the native `paths` filter under `pull_request`, `permissions: {}` at the top, a `concurrency` block with `cancel-in-progress: true`, the `env` of `DO_NOT_TRACK` and `UV_MANAGED_PYTHON`, and a job with `permissions` of `contents: read`. The new workflow copies this form but starts on `pull_request` only.
- PARTLY STALE ISSUE TEXT: the issue names `JOB_LIMIT_MINUTES`, `PATH_CHECKS`, the test `test_the_design_tokens_job_builds_the_tokens_only_when_a_path_of_its_filter_changes` and a parity allowlist. `search_code` for `JOB_LIMIT_MINUTES` gave `No match.` `search_code` for `PATH_CHECKS` matched only the test name at `tests/commands/test_roadmap_review.py:80`, which is unrelated. `search_code` for `design-tokens` under `tests` matched only the roadmap eval fixture of issue 4906, and `search_code` for `dorny` under `tests` matched only `tests/fixtures/roadmap/alternatives_census.json:24`. The file `tests/invariants/test_workflow_contracts.py` holds only an empty heading at line 379, `The design tokens job (#5184)`, and no test of this job. So no test or table holds the old job, and the plan changes no test. The generic limit test in `tests/invariants/test_workflow_contracts.py` covers the new file.
- No test asserts a value of a workflow file (rule of the repository), so the plan adds no contract test for the new workflow. The proof is `uv run devops ci --check --only actionlint,zizmor`.
- Docs that name the old placement, from `search_code` for `Design Tokens` under `docs`: `docs/SDLC.md:253` (the heading of the section), `docs/SDLC.md:225` (the list `rule-pack.yml`, `docs-site.yml` and `image-pins.yml`) and `docs/DESIGN.md:67` (the bullet `The CI job "Design Tokens"`). `src/devops_cli/roadmap/runner_tools.py:278` says that only the Design Tokens job runs Style Dictionary, which stays true after the move.
- #4653 is closed: `read_issue` 4653 gave `closed (completed)`, and its filtered workflow `.github/workflows/image-pins.yml` exists. So the item has no blocker. `docs/adr/0004-ci-is-the-authoritative-gate.md` was not read in this run: not checked. The refine block of the issue says the check is not required; the move changes no ruleset.
- No function of the plan needs a checkout, a client or a network. No new program is introduced: `uv run devops ci --check --only actionlint,zizmor` uses `actionlint` and `zizmor`, which the Runner tools list names as in the image (not NOT_IN_RUNNER); no pod setting changes. The failure class of the verify is a lint finding, which the action `repair` handles.
- No `! git grep` command is planned, and no constant is relied on.

## Existing Tool Considered

The native on.pull_request.paths filter of GitHub Actions, as image-pins.yml, rule-pack.yml and docs-site.yml already use it. The change builds no code and deletes the dorny/paths-filter step of the job design-tokens in ci.yml.

## Dependencies

- #4653: it moved four checks into filtered workflows and set the SDLC rule on the native `on.pull_request.paths` filter that this item reuses; the issue is closed and its work is in the tree.
