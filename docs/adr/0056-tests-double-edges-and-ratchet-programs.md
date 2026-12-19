---
status: accepted
date: 2026-12-05
decision-makers: [owner]
issue: 5250
tracker: 5233
supersedes: ["0007"]
body-hash: e3cbead2738a6308d0b6bb7e43cfc894ceb73607aa99c9096947fe32d17edac6
---

# Tests double edges and ratchet live programs

## Context and Problem Statement

[ADR 0007](0007-tests-double-only-process-edges.md) set the rule that tests double only process edges through one seam per edge and start no system program. Since then, pre-commit hooks and `Makefile` targets replaced `devops ci` (#8041, #8042, #8578), contract suites for sandbox and OpenSpec moved under opt-in markers, and the suite kept 67 `@pytest.mark.live` marks across 29 binaries while skipping missing tools on host state. This record keeps the seam, fake, and clock rules of ADR 0007 in force, enforces an allowlist ratchet on `@pytest.mark.live` at collection, moves the OpenSpec contract suite to `make test-openspec`, and records the deferred cleanups.

## Decision Drivers

- A test must run the same inside the devcontainer and on a stock GitHub-hosted runner without extra host setup.
- Every external edge has one seam in `src/devops_cli` and one shared fake in `tests/support/fakes/`.
- New tests must not add arbitrary host program dependencies while existing live marks migrate cleanly.

## Considered Options

- **Enforced edge seams with `LIVE_ALLOWLIST` and `LIVE_EXTERNAL_ALLOWLIST` ratchet at collection**: chosen.
- **Patching at the HTTP or SDK library boundary alone**: rejected, because SDK stacks and pooled clients bypass single class swaps.
- **Passing every client down the call graph as parameters**: rejected, because it rewrites hundreds of signatures for no gain over one seam per edge.
- **Allowing internal `devops_cli` patches with a stated reason**: rejected, because exceptions accumulate until the convention loses force.
- **`freezegun` for wall-clock tests**: rejected, because its frozen monotonic clock hangs asyncio and tenacity waits.
- **Removing the host skip (`_missing_live_binary`) and external live marks now**: deferred until `#8639` migrates the 15 external live marks.
- **Removing the implicit `git` allowance in `_is_allowed_process` now**: deferred until `#8655` migrates tests that start real `git` to `git_fake`.

## Decision Outcome

Chosen option: "Enforced edge seams with `LIVE_ALLOWLIST` and `LIVE_EXTERNAL_ALLOWLIST` ratchet at collection", keeping hermetic isolation while ratcheting live-marked external programs down to zero.

- **One seam and one fake per edge.** Tests replace only external edges (`subprocess`, network, GitHub, AI models, Kubernetes, Docker, Valkey, Qdrant, OTLP, keyring, wall clock) through each edge's seam and shared fake under `tests/support/fakes/`. No test patches internal `devops_cli` names or imports private names.
- **Collection program allowlist ratchet.** `tests/support/live_marks.py` defines `LIVE_ALLOWLIST` (base programs present in both the devcontainer and runner images, checked against `RUNNER_TOOLS` sources `BASE` and `DEVTOOLS`) and `LIVE_EXTERNAL_ALLOWLIST` (existing external live marks pending `#8639`). `check_live_marks` fails collection with `pytest.UsageError` when any test under `tests/` carries `@pytest.mark.live(...)` outside `LIVE_ALLOWLIST | LIVE_EXTERNAL_ALLOWLIST`.
- **Opt-in real-tool contract suites.** `bwrap` (`make test-bwrap`) and `openspec_contract` (`make test-openspec`) run in `Static Analysis` CI and are deselected in default test runs. All other process tests use `process_fake`, `git_fake`, `openspec_fake`, or `scanner_fake`.
- **Wall clock and waiting.** Wall-clock reads use `time-machine` and library sleep/clock parameters (`core.clock`), never `freezegun`.

### Consequences

- Good, because any new `@pytest.mark.live` binary outside the base allowlist and external ratchet stops at pytest collection before tests run.
- Good, because `openspec_contract` runs in CI under `Static Analysis` instead of skipping silently on runner shards.
- Bad, because `_missing_live_binary` host skips and the implicit `git` allowance stay active until `#8639` and `#8655` complete.

### Confirmation

`tests/roadmap/test_live_allowlist.py`, `make test-openspec`, `tests/invariants/test_hermetic_floor.py`, `tests/invariants/test_adr_records.py`, and `tests/invariants/test_adr_superseded_citations.py`.

## More Information

- [docs/TESTING.md](../TESTING.md): test vocabulary, seams, fakes, hermetic floor, and clock rules.
- [ADR 0007](0007-tests-double-only-process-edges.md): superseded edges and process-doubling record.


## Status History

2026-12-11: Host skip (`_missing_live_binary`) removed, `LIVE_EXTERNAL_ALLOWLIST` emptied, and opt-in `browser` marker (`make test-browser`) added (#8639).

2026-12-19: The implicit `git` allowance of `_is_allowed_process` removed; a real git start needs `@pytest.mark.live("git")` (#8655).
