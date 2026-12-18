# Design: #10616

## Context

The required check `OpenSpec` runs the job `openspec` of `.github/workflows/ci.yml` (`.github/workflows/ci.yml:140-186`). The job uses the container of the devtools image and calls `.github/actions/setup-toolchain` at `.github/workflows/ci.yml:158` before it runs any OpenSpec command. The action runs one `uv sync --locked` with `UV_MALWARE_CHECK: "1"` in the step `Synchronize dependencies` (`.github/actions/setup-toolchain/action.yml:71-87`).

At `e95283e` and at `9979ac8`, all commands of the job pass when the tree runs on a host with a ready dependency cache. The job output of the failed run of `e95283e` is not in the issue body. The repository documents one failure of the sync step that does not depend on the tree: `uv` stops when the `api.osv.dev` lookup fails, and `uv` has no setting that turns that error into a warning or lengthens the retry (`pyproject.toml:400-405`). The archived change folder `openspec/changes/archive/2026-11-18-4881-an-osv-lookup-error-of-uv-stops-a-gate-command/proposal.md` records the error text and that the same command passed a minute later.

## Goals / Non-Goals

**Goals:**

- Let a short network or OSV lookup failure in `Synchronize dependencies` fail once and pass on a later attempt.
- Keep `UV_MALWARE_CHECK=1` on every install attempt.
- Keep a persistent failure a failure, with the same non-zero exit and error output.

**Non-Goals:**

- Change the OpenSpec commands or the OpenSpec validation rules.
- Change `UV_MALWARE_CHECK` or the install policy of `openspec/specs/uv-malware-check/spec.md`.
- Change the job or step timeouts of the `OpenSpec` job.
- Add a remote action or a new program.

## Decisions

### D1. Bounded retry in the shared setup action

Replace the single `uv sync --locked "$@"` call in `.github/actions/setup-toolchain/action.yml` with a loop of at most 3 attempts and a 10-second pause between attempts:

```bash
attempt=1
until uv sync --locked "$@"; do
  if [ "$attempt" -ge 3 ]; then
    exit 1
  fi
  attempt=$((attempt + 1))
  sleep 10
done
```

The argument list built from `DEPENDENCY_GROUP` and `COMPILE_BYTECODE`, the step environment (including `UV_MALWARE_CHECK: "1"`), the step name, and the action inputs stay as they are. The failing attempt prints the `uv` output as today, and the third failure exits 1. A retry after a partial download reuses the cache of the first attempt. The maximum added time of a persistent failure is 20 seconds.

The action is shared by 15 `uses:` callers in 10 workflow files (`grep -rn 'uses: \./\.github/actions/setup-toolchain' .github/workflows | wc -l` prints 15). Each caller gets the same bounded retry, so the OpenSpec job and every other job that syncs the toolchain get the same protection.

### D2. Retry every non-zero sync exit

The loop retries any non-zero exit of `uv sync --locked`. It does not parse the error text. The error message for a failed lookup is not a stable interface of `uv`, and a download timeout or an HTTP failure has a different text from the DNS failure recorded in the archived change folder `openspec/changes/archive/2026-11-18-4881-an-osv-lookup-error-of-uv-stops-a-gate-command/proposal.md`. A deterministic failure, such as a lock mismatch, costs 20 seconds of pause and then fails with the original error. The job then shows the same failure as today.

## Rejected alternatives

- **Set `UV_MALWARE_CHECK` to `0` in `Synchronize dependencies`.** `openspec/specs/uv-malware-check/spec.md` requires each install step to set it to `1`, and the check must stay on while packages can arrive. Rejected.
- **Set `UV_HTTP_RETRIES` or another `uv` setting for the retry.** `pyproject.toml:400-405` states that `uv` has no setting that reports an OSV lookup error as a warning or lengthens its retry, and links `https://github.com/astral-sh/uv/issues/23537`. Rejected.
- **Run the OpenSpec commands on the runner host with `actions/setup-node` and `npm ci`.** The archived design `openspec/changes/archive/2026-12-11-8137-openspec-style-dictionary-devtools/design.md` records that a network stall in `npm ci` exhausted the 6-minute job limit, and that the devtools image provides `openspec` and `node`. Rejected.
- **Add a third-party retry action.** It adds a new remote action dependency and a SHA pin for one shell loop. The repository forbids unpinned remote actions (`tests/invariants/test_workflow_contracts.py`, `test_every_remote_action_is_pinned_to_a_commit_sha`). Rejected.
- **Rerun the failed check by hand when it fails.** A required check blocks the merge and each merge gets a new run on `main`, so a manual rerun does not stop the next occurrence. Rejected.

## Risks / Trade-offs

- A deterministic `uv sync` failure now takes 20 seconds longer before it fails. The pause is bounded, and the final exit and message stay the same.
- A network failure that lasts longer than about 20 seconds still fails the job. The retry does not hide the error or bypass the malware check.
- A container image pull or a runner failure before the action starts is outside the retry. The post-merge check in `tasks.md` reads the next `OpenSpec` conclusion on `main`.

## Open questions

- The issue body does not include the failed step log of the `OpenSpec` run at `e95283e`. This plan cannot confirm whether the failed step was `Synchronize dependencies`, the container image pull or another step. The retry covers the documented failure of the repository's install step. A future failure that is not in `Synchronize dependencies` needs its own incident record with the failed log.
- The `OpenSpec` job has `timeout-minutes: 6` while its four step limits add to 9 minutes (`2 + 2 + 3 + 2`) (`.github/workflows/ci.yml:163-182`). No run timing or failed log is available to show that a timeout caused this incident, so this change does not change the limits.
