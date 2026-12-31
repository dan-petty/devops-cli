# Design

## Context

See `proposal.md` - Why. At plan time, six files name `ghcr.io/dan-petty/devtools:1.25.2@sha256:366ec26f2b22d26f94dbb205c9d9cd532f4e8ff3c9c576a515945c8a26545a0f`: `.devcontainer/Dockerfile:10`, `Dockerfile:16`, `.github/workflows/ci.yml:154`, `.github/workflows/design-tokens.yml:50`, `.github/workflows/pr-checks.yml:39` and `.github/workflows/rule-pack.yml:42`. Commit `3d07451` changed those six lines from `1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497`, and `git show e465e349d` shows the 1.25.0 reference in the same six lines.

The composite action `.github/actions/devtools-commands/action.yml` reads the digest from the `FROM` line of `.devcontainer/Dockerfile` (`:35`), builds the cache key `devtools-bin-<os>-<arch>-<digest>-<commands>` (`:41`) and restores `$RUNNER_TEMP/devtools-bin` from `actions/cache` (`:44-49`). It runs `docker buildx build --file .devcontainer/Dockerfile --target devtools-bin` only when the cache misses (`:54-64`). The host jobs of `ci.yml` run on GitHub-hosted `ubuntu-26.04` runners (`:49`, `:267`), and neither the action nor the job sets up `docker/setup-buildx-action` or imports a BuildKit cache. The container jobs (`ci.yml:154`, `design-tokens.yml:50`, `pr-checks.yml:39`, `rule-pack.yml:42`) pull the image directly before their steps.

## Issue reconciliation

The issue's proposed design asks to add `--no-cache` to `.github/actions/devtools-commands/action.yml` and to keep the `1.25.2` reference. This plan records that request as rejected and adopts the restore of `1.25.0` instead. The evidence in D2 shows that `--no-cache` cannot make GHCR serve the missing layer blobs, and that a fresh GitHub-hosted runner holds no BuildKit cache to discard. The plan keeps the issue open as the source of the incident evidence and does not build the rejected design.

## Goals / Non-Goals

**Goals:**

- Restore all six devtools references to the `1.25.0` tag and digest `d744ccd1...` that was in the tree before commit `3d07451`.
- Keep the tag and digest pair, the action cache-key derivation and the workflow structure as they are.
- Prove the result with the workflow validators, the existing pin invariant test and a post-merge live read.

**Non-Goals:**

- Change `.github/actions/devtools-commands/action.yml`, add `--no-cache`, or add a retry or cache import.
- Change other images, product code, tests, documents, settings or dependencies.
- Change the digest of `1.25.2` or publish a new devtools image. The devtools repository owns that image, and Renovate updates the pin.

## Decisions

### D1: Restore the last working reference in all six files

Use `ghcr.io/dan-petty/devtools:1.25.0@sha256:d744ccd126a8651bd1a31a857ceec9bad7a865d4d20d2370ad5fdaf32e524497` in the six lines. The `FROM` line of `.devcontainer/Dockerfile` is the source that the action reads for its cache key, so its change must land with the workflow `container.image` lines. `tests/invariants/test_workflow_contracts.py:77` asserts that every workflow's devtools reference equals the `.devcontainer/Dockerfile` reference, so a partial change fails the invariant and leaves a job on the broken digest.

### D2: Leave the action unchanged and add no `--no-cache`

The failing step's error is `could not fetch content descriptor ... from remote: not found`, a 404 of a layer blob from GHCR. A fresh GitHub-hosted runner starts with an empty Docker and BuildKit store, so `--no-cache` discards no stale cache and changes no request to the registry. The issue shows three distinct missing layer digests across the shards, and the `OpenSpec` container job failed at `Initialize containers` with no buildx step. The action already follows the digest from `.devcontainer/Dockerfile:35` and `:41`; restoring the digest is enough.

### D3: No new test; use the validators, the invariant test and the live read

This change edits workflow and Dockerfile values. `docs/TESTING.md` and the `openspec/config.yaml` spec rule give no pytest test of a manifest or config value. The existing invariant test `tests/invariants/test_workflow_contracts.py:77` proves the six references agree. The proof commands are `uv run pre-commit run check-yaml --all-files --hook-stage manual`, `uv run pre-commit run actionlint --all-files --hook-stage manual`, `uv run pre-commit run zizmor --all-files --hook-stage manual` and `uv run pytest -n 4 tests/invariants/test_workflow_contracts.py`. The post-merge live read checks the required check on `main`.

### D4: Leave the next devtools update to Renovate

`.github/renovate.json:103` matches `ghcr.io/dan-petty/devtools` in the `devtools` group, and `docs/CLUSTER.md:82` states that Renovate moves the tag and digest. A new Renovate update will point the six files at a digest that GHCR serves. This change adds no issue, comment or second pin for it.

## Rejected alternatives

- **Add `--no-cache` to `.github/actions/devtools-commands/action.yml` (the issue's proposed design) and keep 1.25.2.** The error is a registry 404 for a layer blob: `could not fetch content descriptor sha256:... from remote: not found` in the issue. `.github/actions/devtools-commands/action.yml:63-64` runs `docker buildx build` with no `cache-from` and no `cache-to`, and `.github/workflows/ci.yml:267` runs the shard on a fresh GitHub-hosted runner. `.github/workflows/ci.yml:154` runs `OpenSpec` as a container that failed `Initialize containers` with no buildx. `--no-cache` cannot make the registry serve a missing blob.
- **Keep 1.25.2 and rerun the failed jobs.** `Rerun transient` reruns only a `pull_request` run (`github.event.workflow_run.event == 'pull_request'` at `.github/workflows/rerun-transient.yml:33`) and comments on a pull request; `3d07451` is a push to `main`. The check on `main` stays red until a new commit or a manual rerun, and the six files still name the digest with missing blobs.
- **Change only `.devcontainer/Dockerfile` so the copy action uses 1.25.0.** `tests/invariants/test_workflow_contracts.py:77` requires each workflow `container.image` to equal the `.devcontainer/Dockerfile` `FROM` line; a partial change fails that test and leaves the `OpenSpec`, `Semantic PR title`, `Design Tokens` and `Rule Pack Tests` container jobs on 1.25.2.
- **Add a retry around the buildx build.** The cause is the pinned image whose blobs GHCR does not serve; a retry adds shell logic and hides a permanent image fault. The previous digest is in the same tree history and needs one line per file.

## Risks / Trade-offs

- The `1.25.0` layers could also be unavailable if the registry fault is not specific to `1.25.2`. → The issue names the failure only after `3d07451` changed the pin; the post-merge read shows whether the restored digest resolves, and the item stays open with the logs if it does not.
- The `actions/cache` entries of the restored digest could have been evicted. → A miss builds `devtools-bin` from the restored pinned digest through the same action path.
- The rollback drops the `1.25.2` fixes (the `mise` update and the `sudo` PATH fix). → The pin stays on the last working release until Renovate opens an update for a digest that GHCR serves.

## Open Questions

None.
