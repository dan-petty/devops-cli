# Proposal: #7298

## Why

After #7292, the shared tier takes cached issue records of public repositories only (and of private repositories under `sweep`). When a public repository becomes private, existing keys `valkey:roadmap:v1:issue:<owner>/<name>:<number>` remain in Valkey until their 24-hour TTL (`DEFAULT_BRAIN_ISSUE_TTL_SECONDS`) expires. The listing snapshot removes its shared copy at the first private visibility answer so no shared copy stays longer than 1 hour after the change, whereas the issue cache performs no removal and breaks that 1-hour bound.

## What Changes

- When the visibility check returns private for a process that does not send `SWEEP_USER` (`"sweep"`), the issue cache scans `valkey:roadmap:v1:issue:<owner>/<name>:*` (`RepoRef.key` followed by `:`) with `COUNT 500` and unlinks the matching keys once per private answer.
- The scan stops within a budget of 5 seconds and 10,000 keys, failing soft and emitting `devops_cli_valkey_cache_errors_total{op="scan",error="budget"}` when a limit passes; remaining keys expire at their 24-hour TTL.
- Failed `SCAN` or `UNLINK` commands fail soft, send no further command, raise no error to callers, and emit `devops_cli_valkey_cache_errors_total`.
- When at least one key is unlinked, `devops_cli_brain_writes_total{store="issue",result="removed"}` increases by one.
- A process sending `SWEEP_USER` leaves private issue keys intact.
- Update `openspec/specs/project-brain/shared-cache/spec.md` with the 1-hour bound and removal requirements for cached issues.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/shared-cache`: A private answer removes the issue keys of the repository, The sweep user keeps the issue keys, A failed tier fails the removal soft, A private repository's issue entries are shared only under the sweep user

## Impact

- Code: `src/devops_cli/roadmap/stores/brain_issues.py`, `src/devops_cli/roadmap/stores/visibility.py`
- Spec: `openspec/specs/project-brain/shared-cache/spec.md`
- Tests: `tests/roadmap/stores/test_brain_issues.py`

## Feasibility

- `src/devops_cli/valkey/cache.py` exposes `ValkeyCacheTier.scan(cursor, match, count)` and `ValkeyCacheTier.unlink(*keys)`.
- `src/devops_cli/roadmap/stores/brain_issues.py` already resolves repository visibility in `_refusal` before returning `BrainRead.PRIVATE, BrainWrite.PRIVATE`.
- The casefolded `RepoRef.key` followed by `:` ensures keys of `o/n` never match keys of `o/nn`.

## Existing Tool Considered

The alternatives check recorded in #7298 found no open tool that evicts a repository's Valkey issue keys on a visibility transition; the implementation reuses the existing `ValkeyCacheTier.scan`, `ValkeyCacheTier.unlink`, `visibility`, and telemetry primitives inside `devops-cli`. Estimated build cost: ~40,000 tokens and ~3 hours.
