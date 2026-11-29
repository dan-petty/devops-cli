# Design: Service image test stage

## Context

Currently `service-image-test.yml` builds `target: service` and then installs `dev-requirements.txt` and `promtool`/`kubectl` in every shard with `PYTHONPATH=/opt/service-test/boot`. Isolated Python child processes (`python -I`) ignore `PYTHONPATH` and fail to import pytest (`#4857`).

## Goals / Non-Goals

- Goals:
  - Build a `service-test` stage from `service` with `/lock/dev.txt` installed directly into `/app/.venv` and `promtool`/`kubectl` copied from `devtools`.
  - Keep `service` unchanged for production deployment and `release.yml` publishing.
  - Eliminate post-load install steps and `PYTHONPATH` injection in `service-image-test.yml`.
  - Run `service-image-test.yml` on `src/**`, `tests/support/**`, and `**/conftest.py` changes, and keep the copy wrapper timeout at `780` s (< 840 s step timeout).
- Non-Goals:
  - Modifying published image targets or `release.yml`.

## Decisions

- **Build `service-test` from `service`**: Temporary switch to `USER 0:0` installs `/lock/dev.txt` into `/app/.venv` via bind-mounted `uv` and `lock`, copies `promtool`/`kubectl` from `devtools`, then restores `USER 1000:1000`. Wait-free `python -I -c 'import pytest'` works out of the box because packages live in `/app/.venv`.
- **Drop `devtools-commands` from `service-image-test.yml`**: Since `promtool` and `kubectl` come from the `devtools` stage during `Dockerfile` build, shards no longer run `./.github/actions/devtools-commands`.

## Risks / Trade-offs

- Placing `service-test` after `service` means all CI/release callers must specify `--target` (already true across `ci.yml`, `release-image.yml`, and `service-image-test.yml`).
- Wider path triggers run `Service Image Tests` on `src/**` PRs, offset by eliminating 18-36 s per-shard install overhead.
