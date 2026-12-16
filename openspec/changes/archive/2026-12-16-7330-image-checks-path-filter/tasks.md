# Tasks

## 1. Add the bake file and the smoke script (workflows)

Kind: other. Changes: `docker-bake.hcl` (new), `.github/scripts/image-smoke.sh` (new), `.github/actions/image-smoke/action.yml`.

- [x] 1.1 Add `docker-bake.hcl` with the targets `service`, `runner` and `mcp-server` of `Dockerfile`. Each target has one local tag and its registry cache `ghcr.io/<repository>/<target>:buildcache` as `cache-from`, read from `GITHUB_REPOSITORY`, and no `cache-to`. `service` and `mcp-server` keep a `no-cache-filter` on their final stage.
  - Verification: `docker buildx bake --print service runner mcp-server` exits 0 and prints the three targets.
- [x] 1.2 Add `.github/scripts/image-smoke.sh` with the container, size and PID 1 checks of the three targets, reading `TARGET` and `IMAGE_REF`. In `.github/actions/image-smoke/action.yml`, run the script in place of the steps `Run container and size smoke checks` and `Check that PID 1 reaps an orphan`.
  - Verification: `$ bash -n .github/scripts/image-smoke.sh`
  - Verification: `$ ! git grep -n 'Run container and size smoke checks' .github/actions/image-smoke/action.yml`

## 2. Move the image checks to a path-filtered workflow (workflows)

Kind: other. Reads: `.github/workflows/lint.yml` pins in `.github/workflows/ci.yml`. Changes: `.github/workflows/image.yml` (new), `.github/workflows/ci.yml`, `.github/workflows/image-scan-pr.yml`, `.pre-commit-config.yaml`.

- [x] 2.1 Add `.github/workflows/image.yml` with `on.pull_request` (`branches: [main]`) and the allow-list `paths`, `workflow_dispatch`, `permissions: {}` and a concurrency group with `cancel-in-progress: true`. Add the jobs `Service Image` (target `service`) and `Runner Image` (targets `runner` and `mcp-server`, `report-only-targets: runner`). Each job calls the reusable workflow `dan-petty/github-workflows/.github/workflows/image.yml` at the commit of `v0.22.3` with the tag in a comment, grants only `contents: read` and `security-events: write`, passes `gate-severity: CRITICAL` and the limits as inputs, and skips a `release-please--` branch of this repository.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`
- [x] 2.2 Delete the jobs `service-image` and `mcp-server-image` of `.github/workflows/ci.yml`, with their step `Detect Image Content Changes`, their `if` guards and their `fetch-depth: 0` checkout.
  - Verification: `$ ! git grep -nE 'Detect Image Content Changes|^  (service-image|mcp-server-image):' .github/workflows/ci.yml`
- [x] 2.3 Name `.github/workflows/image.yml` as the owner of the image path list: update `.github/workflows/image-scan-pr.yml` (same list, `docker-bake.hcl` and `.github/scripts/image-smoke.sh` added, `image.yml` in place of `ci.yml`) and the hook `image-scan-paths`, which reads the two `on.pull_request.paths` lists and fails when they differ.
  - Verification: `$ uv run pre-commit run image-scan-paths --hook-stage manual --all-files`

## 3. Documents and living specs (documents)

Kind: documents. Changes: `docs/SDLC.md`, `docs/CLUSTER.md`, `RELEASE_CYCLE.md`, `openspec/specs/**`.

- [x] 3.1 In `docs/SDLC.md`, add `image.yml` to the list of path-filtered workflows of the rule `Where a Check Runs`, and name `on.pull_request.paths` of `image.yml` as the list that `image-scan-pr.yml` mirrors. In `docs/CLUSTER.md`, `RELEASE_CYCLE.md` and the living specs `ci-devcontainer-image`, `ci-image-scan`, `ci-image-smoke`, `container-image-layers`, `mcp-server-image`, `release-images` and `roadmap-implement-runner`, name `image.yml` where the text named an image job, a smoke test or a scan of `ci.yml`. Change no ADR and no `CHANGELOG.md`.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run openspec-validate --hook-stage manual --all-files`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 7330-image-checks-path-filter`.
- Pending an agent: after the merge, open a pull request that changes only `docs/index.md`, and run `uv run devops gh run list --workflow image.yml --branch <branch> --json databaseId --jq 'length'`. Post in one comment on the item that the command prints `0`, so a docs-only pull request starts no image run.
