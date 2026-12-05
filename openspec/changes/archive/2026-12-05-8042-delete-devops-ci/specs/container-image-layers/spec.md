## MODIFIED Requirements

### Requirement: The uv-seed image pre-populates the dev dependency cache
The `Dockerfile` SHALL define, before `service`, a `uv-seed-build` stage `FROM devtools` that fills `/cache` from the dev requirements and the stub project that the `lock` stage gives, and a `uv-seed` stage `FROM scratch` that holds `/cache` and a `/seed.json` matching `_seed_fits`. A change of the project version MUST NOT change the cache layer.

#### Scenario: The seed target builds and a default build still builds service
- **WHEN** `uv run pre-commit run hadolint --all-files` runs after adding `uv-seed-build` and `uv-seed` before `service` in `Dockerfile`
- **THEN** `hadolint` exits 0 and reports no warning or error for `Dockerfile`, and `test_service_dockerfile_base_images_pinned_by_digest` passes with `FROM scratch AS uv-seed`

#### Scenario: A checkout syncs from the seed with no network
- **WHEN** the stage `uv-seed-smoke` of `smoke.Dockerfile` runs on the seed
- **THEN** `uv sync --locked --group dev --offline` exits 0, and `ruff`, `pytest` and `mypy` run

#### Scenario: A release keeps the cache layer
- **WHEN** a person builds `--target uv-seed`, changes only the project version in `pyproject.toml` and `uv.lock`, and builds it again
- **THEN** the build takes the cache layer from cache, and the digest of that layer is the same

### Requirement: CI validates the uv-seed target
The `mcp-server-image` job of `.github/workflows/ci.yml` SHALL bake `uv-seed` with `cache-from` pointing at `uv-seed:buildcache` and `push: false`, verify `seed.json` and an offline `--network none` sync against `devops-cli-runner:local`, and scan `devops-cli-uv-seed:local` under `trivy-image-uv-seed`.

#### Scenario: CI workflow checks accept the uv-seed bake and smoke steps
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs after editing `.github/workflows/ci.yml`
- **THEN** the command exits 0 and reports no finding in `.github/workflows/ci.yml`

### Requirement: Release publishes and verifies the uv-seed image
`.github/workflows/publish.yml` SHALL include `uv-seed` in its `image` matrix (`category: trivy-image-uv-seed`, `scan-exit-code: "1"`), and `.github/workflows/release-image.yml` SHALL smoke-test `seed.json` and offline `--network none` sync in `verify` when `inputs.image == 'uv-seed'`.

#### Scenario: Release workflow checks accept the uv-seed matrix entry and smoke test
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs after editing `.github/workflows/publish.yml` and `.github/workflows/release-image.yml`
- **THEN** the command exits 0 and reports no finding in `.github/workflows/publish.yml` or `.github/workflows/release-image.yml`
