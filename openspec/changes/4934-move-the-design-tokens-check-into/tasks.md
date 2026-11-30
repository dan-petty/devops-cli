# Tasks

## 1. Move the Design Tokens job into its own workflow

Kind: other. Reads: `.github/workflows/ci.yml`, `.github/workflows/image-pins.yml`. Changes: `.github/workflows/design-tokens.yml` (new), `.github/workflows/ci.yml`.

- [ ] 1.1 Create `.github/workflows/design-tokens.yml` in the form of `.github/workflows/image-pins.yml`: name `Design Tokens`, `on.pull_request` with types opened, synchronize and reopened, branches main and `paths` with `design/**`, `package.json`, `package-lock.json`, `src/devops_cli/design/**`, `docs/assets/css/**`, `.github/labels.yml`, `Makefile` and `.github/workflows/design-tokens.yml`. Add `permissions: {}`, the concurrency group of `github.workflow` and `github.ref` with `cancel-in-progress: true`, and the env `DO_NOT_TRACK` and `UV_MANAGED_PYTHON`. Move the job `design-tokens` with its comment, name `Design Tokens`, `runs-on: ubuntu-26.04`, `timeout-minutes: 5`, the release-pull-request condition and `permissions` of `contents: read` only. Keep the steps checkout, uv toolchain, Node, Style Dictionary install, build, output check and design tests, with their limits, and drop the `Detect Design Token Changes` step and each `if` on `steps.changes.outputs.design`. Then remove the job `design-tokens` and its comment from `.github/workflows/ci.yml`
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor` passes

## 2. Update the documents of the Design Tokens check

Kind: other. Reads: `docs/SDLC.md`, `docs/DESIGN.md`. Changes: `docs/SDLC.md`, `docs/DESIGN.md`.

- [ ] 2.1 In `docs/SDLC.md`, rename the section `The Design Tokens (`ci.yml`, `design-tokens`)` to name `design-tokens.yml`, say that the native `on.pull_request.paths` filter starts the workflow, and list `design-tokens.yml` in place of `ci.yml` in the filter. Remove the sentence that the job skips its steps and reports success. Add `design-tokens.yml` to the list of `rule-pack.yml`, `docs-site.yml` and `image-pins.yml` in the rule of `Where a Check Runs`. In `docs/DESIGN.md`, change the bullet `The CI job "Design Tokens"` to say that the workflow `design-tokens.yml` starts on a pull request that changes a path of its filter, with the workflow file in place of `ci.yml`
  - Verification: `$ uv run devops ci docs` passes
- [ ] 2.2 Edit `docs/SDLC.md` and `docs/DESIGN.md` so that they name `.github/workflows/design-tokens.yml` and its native paths filter
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A pull request that changes no path of the filter starts no `Design Tokens` job.
- Group 1: The check keeps its name `Design Tokens`.
- Group 1: A change to `ci.yml` alone does not start it.
