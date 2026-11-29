# Change: Run Service image suite in a service-test stage

## Why

Each shard of `Service Image Tests` currently exports and installs dev dependencies into a mounted directory, copies `promtool` and `kubectl` separately, and uses `PYTHONPATH`/`sitecustomize.py` at runtime, adding 18-36 s per shard and causing `-I` isolated-interpreter failures like `#4857`. In addition, the workflow path filter omits `src/**`, `tests/support/**`, and `conftest.py`, allowing source changes to break `main` without running in-image tests.

## What Changes

- **Add `service-test` Dockerfile stage**: Define `FROM service AS service-test` in `Dockerfile` installing `/lock/dev.txt` into `/app/.venv` with `uv pip install --require-hashes --no-deps` and copying `promtool` and `kubectl` from `devtools` (leaving the shipped `service` stage without pytest or dev tools, and never publishing `service-test`).
- **Switch `service-image-test.yml` to `service-test`**: Build `target: service-test`, remove post-load dependency/tool install steps and `PYTHONPATH`/`sitecustomize.py`, bound the copy wrapper to `780` s (under the 840 s step timeout), and widen `on.pull_request.paths` to include `src/**`, `tests/support/**`, and `**/conftest.py`.
- **Update docs and tests**: Update `tests/invariants/test_service_image.py`, `tests/ci/test_fail_to_pass.py`, `docs/SDLC.md`, and `openspec/specs/ci-service-image-tests/spec.md`.

## Impact

- Affected specs: `ci-service-image-tests`
- Affected files: `Dockerfile`, `.github/workflows/service-image-test.yml`, `tests/invariants/test_service_image.py`, `tests/ci/test_fail_to_pass.py`, `docs/SDLC.md`
