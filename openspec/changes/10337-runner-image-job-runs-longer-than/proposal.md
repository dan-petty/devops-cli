# Proposal

## Why

The `Runner Image` job of `.github/workflows/image.yml` takes 396 s on average over the four successful pull request runs of 2026-12-16, above the 360 s limit of AGENTS.md rule 5 (#10337). The job calls the reusable image workflow at `v0.22.3`, which builds in a Buildx builder container and copies each image to the Docker Engine as a tar file. Run 49843127939 took 518 s: 271 s in the build step and 127 s in the scan step, and the log holds `sending tarball` with 22.7 s and 88.8 s.

## What Changes

- Inline the `runner-image` job of `.github/workflows/image.yml`. It builds the `runner` and `mcp-server` targets from `docker-bake.hcl` with the Buildx `docker` driver in the Docker Engine of the runner, with no builder container and no tar copy.
- Smoke-test each target with `.github/actions/image-smoke` and scan each target with `.github/actions/image-scan`. The two scans run as background steps and the job waits for both. The `runner` scan keeps exit code 0; the `mcp-server` scan keeps the CRITICAL gate with exit code 1.
- Keep the job name `Runner Image`, its path-filtered workflow, its `release-please--` skip condition, its permissions and its timeouts. Do not change `service-image`, `release-image.yml`, `docker-bake.hcl` or the path list.
- Update the comments of `.github/workflows/image.yml` and `.github/scripts/image-smoke.sh` that say the runner job calls the reusable workflow.
- Carry spec deltas for the changed CI behavior in `ci-image-scan`, `ci-image-smoke`, `container-image-layers`, `mcp-server-image`, `roadmap-implement-runner` and `ci-job-time`. The change alters workflow behavior that consumers and the live checks observe, so it carries deltas and does not set `skip_specs`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-image-scan`: the `runner-image` job calls `.github/actions/image-scan` directly; the two scans run as background steps; the HIGH gate text names the `runner-image` inputs.
- `ci-image-smoke`: the `runner-image` job calls `.github/actions/image-smoke` for `runner` and `mcp-server`; only `service-image` calls the reusable workflow.
- `container-image-layers`: `runner-image` builds in the Docker Engine with the Buildx `docker` driver; `service-image` keeps the reusable workflow builder; a new requirement states the no-tar-copy behavior.
- `ci-job-time`: a new requirement states that the mean of 10 successful `Runner Image` pull request runs stays under 360 s.
- `mcp-server-image`: the release gate and the `Runner Image` job both call `.github/actions/image-smoke` and share the script.
- `roadmap-implement-runner`: the pull request check scenario names the inlined build instead of the reusable workflow inputs.

## Impact

- Workflow: `.github/workflows/image.yml` (`runner-image` job).
- Comments: `.github/workflows/image.yml`, `.github/scripts/image-smoke.sh`.
- Living specs: the six capabilities above.
- No change under `src/`, `tests/`, `Dockerfile`, `docker-bake.hcl`, `release-image.yml` or the release jobs.
- No new dependency or tool. The job uses the Buildx of the runner, `docker/bake-action`, and the existing local smoke and scan actions.

## Feasibility

The premise was confirmed on 2026-12-16 against this checkout (git 2.55.0, actionlint 1.17.1, zizmor 1.33.1, OpenSpec 2.4.1). The library workflow source at `v0.22.3` is not in this checkout; the issue run log and the archived design record its behavior.

- `.github/workflows/image.yml:58-78` shows the `runner-image` job calls `dan-petty/github-workflows/.github/workflows/image.yml` at `658207514dc9a299242c710df651b101c15c2961` (`v0.22.3`) with targets `runner` and `mcp-server`, `report-only-targets: runner`, `gate-severity: CRITICAL`, and timeouts 18, 12 and 4.
- `openspec/changes/archive/2026-12-16-7330-image-checks-path-filter/design.md:9` records that the reusable workflow sets up a Buildx builder and loads each image as a tar file, and that `dan-petty/github-workflows#277` removes the copy.
- The issue records four successful pull request runs with a mean of 396 s (281, 310, 473 and 518 s). Run 49843127939 took 518 s: 271 s build, 127 s scan, and `sending tarball` of 22.7 s and 88.8 s.
- `docker-bake.hcl:14-29` defines the `runner` and `mcp-server` targets with their local tags and `cache-from` refs from `GITHUB_REPOSITORY`. `docker-bake.hcl` has 3 targets in total.
- `.github/actions/image-smoke/action.yml:18-35` runs the `smoke.Dockerfile` stage and `.github/scripts/image-smoke.sh` for one target.
- `.github/actions/image-scan/action.yml:48-98` gives each `category` its own Trivy cache directory, prints the findings, uploads the SARIF, and gates on CRITICAL with the `exit-code` input.
- `git show e11881c51 -- .github/workflows/ci.yml` shows the earlier fix #7207 removed `docker/setup-buildx-action` from the image jobs of `ci.yml` and built in the Docker Engine. `git show 42fcd9cc1^:.github/workflows/ci.yml` has no `setup-buildx-action` and has the background scan steps and `wait-all:` at lines 721-755. The issue reports that old job had a median of 283 s and at most 348 s over 15 pull request runs.
- `yq -r '.jobs | keys | join(", ")' .github/workflows/image.yml` prints `service-image, runner-image`. The path filter and the two job names do not change.

## Existing Tool Considered

Buildx (`https://deps.dev/go/github.com%2Fdocker%2Fbuildx`, Apache-2.0, MPL-2.0, last activity 2026-11-19, maintained) and `docker/bake-action` cover the build: the `docker` driver builds with the BuildKit library of the Docker Engine and stores the image in the Docker Engine image store, so no tar copy is necessary. The existing `.github/actions/image-smoke` and `.github/actions/image-scan` cover the smoke test and scan. The change adds no build code of its own.

The change deletes no code under `src/`. It deletes the reusable-workflow call and its `with` inputs of the `runner-image` job at `.github/workflows/image.yml:63-78`.
