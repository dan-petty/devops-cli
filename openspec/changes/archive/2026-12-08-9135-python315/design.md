# Design

## Decisions
- Use `fakeredis[valkey]==2.41.0` without the `lua` extra (`lupa==2.8` has no `cp315` `manylinux_x86_64` wheel and the devcontainer, `runner`, and `service-test` images intentionally omit `gcc`).
- Replace the Lua script in `ValkeyCacheTier.unlink_if_expiring` with `ValkeyClient.unlink_if_expiring` (`WATCH` + `PTTL` + `MULTI/EXEC UNLINK`) to preserve atomic stale-key eviction and full unit-test coverage without Lua.
- Pin `.devcontainer/Dockerfile` venv creation explicitly to `/usr/bin/python3.15` so it does not pick Debian sid's default `/usr/bin/python3` (`3.14`).
- Replace hardcoded `"python:3.14-slim"` assertions in sandbox tests with `DEFAULT_SANDBOX_IMAGE` so future Python minor bumps require no test-fixture edits.

## Rejected alternatives
- Installing `gcc` into the devcontainer, `runner`, and `service-test` images to compile `lupa==2.8` from source: rejected because `smoke.Dockerfile` explicitly forbids compilers in shipped images and adding `gcc` bloats images and build times.
- Staying on Python 3.14 until `lupa` publishes `cp315` wheels: rejected per owner decision to drop `lupa` and affected Lua tests and standardize on Python 3.15 now.
