# Proposal: #12312

## Why

The required check `Tests & Coverage` failed on `main` at commit `3d07451` (#12312). Every shard failed the step `Copy promtool and kubectl from the devtools image`. Its log ends with `could not fetch content descriptor sha256:... (application/vnd.oci.image.layer.v1.tar+gzip) from remote: not found`. Three shards name three different layer digests (`ba37ef4311c73a06146bbb2d5bb7ac0e94ec1289c700e86735ed2eaaa7598b63`, `9df6dfddf6770edbba73d23587254deaab19d4ac5db8cb0eef8399ffff1c2812` and `b252cd573b085542edfd2aecf1f4feb2b9c54cfcf2e69e33aa72dde7af086b0c`). The issue also lists failures of `Static Analysis`, `Image Pins` and the `OpenSpec` job at `Initialize containers`; the logs of those jobs were not read.

Commit `3d07451` changed the devtools image reference in six files from `ghcr.io/dan-petty/devtools:1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497` to `ghcr.io/dan-petty/devtools:1.25.2@sha256:366ec26f2b22d26f94dbb205c9d9cd532f4e8ff3c9c576a515945c8a26545a0f`. The fault is in the image that the registry serves, not in a BuildKit cache. The `OpenSpec` job pulls the same image as `container.image` with no `docker buildx` step and no action cache, and failed at `Initialize containers` before its steps.

The issue's proposed design asks to add `--no-cache` to the copy action and to keep the 1.25.2 reference. This plan does not adopt that design, and the evidence rejects it. `--no-cache` cannot make the registry serve a missing layer blob, and a fresh GitHub-hosted runner holds no BuildKit cache to discard. A plan that keeps 1.25.2 and adds `--no-cache` would leave the six files on the digest with missing blobs. The plan therefore reconciles the issue with the observed cause by restoring the last working reference. `design.md` records this decision and the rejected alternative.

## What Changes

- Restore the devtools image reference in the six files to `ghcr.io/dan-petty/devtools:1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497`: `.devcontainer/Dockerfile:10`, `Dockerfile:16`, `.github/workflows/ci.yml:154`, `.github/workflows/design-tokens.yml:50`, `.github/workflows/pr-checks.yml:39` and `.github/workflows/rule-pack.yml:42`. Change no other line.
- Keep `.github/actions/devtools-commands/action.yml` as it is. It reads the digest from the `FROM` line of `.devcontainer/Dockerfile` (`:35`) and keys its `actions/cache` entry with that digest (`:41`). It restores the commands of the restored image on a cache hit and builds `devtools-bin` from that digest on a miss. Add no `--no-cache`.
- Change no product code, test, document, setting, dependency or other manifest. No new test: this is a workflow and image-pin change, and `docs/TESTING.md` and the `openspec/config.yaml` spec rules forbid a test that asserts a manifest or config value. The proof is the existing workflow invariant test `tests/invariants/test_workflow_contracts.py:77`, the workflow validators and the post-merge live read.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `devcontainer-image-tools`: add one requirement that every reference of the devtools image names one tag and digest, that the copy action reads that digest, and that the workflow validators and a live read prove it.

## Impact

- Changed: `.devcontainer/Dockerfile`, `Dockerfile`, `.github/workflows/ci.yml`, `.github/workflows/design-tokens.yml`, `.github/workflows/pr-checks.yml`, `.github/workflows/rule-pack.yml`.
- Unchanged: `.github/actions/devtools-commands/action.yml`, `src/`, `tests/`, documents, settings, dependencies.
- Set census: six `ghcr.io/dan-petty/devtools` reference lines in the two Dockerfiles and four workflow files from `git grep -n -E 'ghcr\.io/dan-petty/devtools:[^@ ]+@sha256:[0-9a-f]{64}' -- Dockerfile .devcontainer/Dockerfile .github/workflows`. All six get the same 1.25.0 tag and digest. The only other `ghcr.io/dan-petty/devtools` line is the Renovate package name in `.github/renovate.json:103`.
- Renovate owns the next update of the devtools image in its `devtools` group (`.github/renovate.json:103`). It opens a new update when the registry serves all layers of a newer digest.

## Feasibility

**Premise verdict:** holds

- `git log origin/main --format='%h %ci %s' -1` at plan time gives `3d07451b5 2026-12-31 16:28:04 +0000 fix(deps): update dan-petty/devtools Docker tag to v1.25.2`. `git show 3d07451b5 --stat` gives the six files, each a one-line change of the devtools reference from `1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497` to `1.25.2@sha256:366ec26f2b22d26f94dbb205c9d9cd532f4e8ff3c9c576a515945c8a26545a0f`. Commit `e465e349d` set the 1.25.0 reference at 2026-12-31 14:27:58 +0000, and `3d07451b5` set 1.25.2 at 16:28:04 +0000.
- The failure text in the issue (`could not fetch content descriptor ... from remote: not found`) is a registry fetch failure, not a local cache miss. The failing step runs `docker buildx build` only when the `actions/cache` entry for the digest and commands misses (`.github/actions/devtools-commands/action.yml:54-64`). The shard job runs on `ubuntu-26.04` (`.github/workflows/ci.yml:267`) with no `docker/setup-buildx-action` step and no BuildKit cache import. The `OpenSpec` job runs the image as `container.image` (`.github/workflows/ci.yml:154`) and failed `Initialize containers` before any step; that path runs no `docker buildx` and no action cache.
- Six lines name the devtools image at plan time: `git grep -n -E 'ghcr\.io/dan-petty/devtools:[^@ ]+@sha256:[0-9a-f]{64}' -- Dockerfile .devcontainer/Dockerfile .github/workflows` gives `Dockerfile:16`, `.devcontainer/Dockerfile:10`, `.github/workflows/ci.yml:154`, `.github/workflows/design-tokens.yml:50`, `.github/workflows/pr-checks.yml:39` and `.github/workflows/rule-pack.yml:42`; all six name `1.25.2@sha256:366ec26f...`.
- `tests/invariants/test_workflow_contracts.py:77` compares the devtools reference of every workflow with the `FROM` line of `.devcontainer/Dockerfile`; a partial change fails it.
- Not confirmed from this checkout: the live state of GHCR after `2026-12-31T16:51Z`. `skopeo inspect --no-creds --raw docker://ghcr.io/dan-petty/devtools@sha256:366ec26f2b22d26f94dbb205c9d9cd532f4e8ff3c9c576a515945c8a26545a0f` fails with `Get "https://ghcr.io/v2/": EOF` because the egress proxy refuses the registry. The plan relies on the issue logs and on git history for the last working reference. The post-merge read checks the result.

## Existing Tool Considered

The alternatives check of the issue body (2026-12-31) records no open tool. The repository's Renovate configuration already owns the devtools tag and digest in the `devtools` group (`.github/renovate.json:103`), and `docs/CLUSTER.md:82` states that Renovate moves both. The change uses the previous reference from git history and adds no tool. Nothing is built, so the written cost is six one-line edits, under 1,000 tokens and minutes to apply and review. Internal code deleted: none.
