# Proposal

## Why

`devops k8s volume move <namespace>/<claim>` keeps only the last 400 characters of a failed pv-migrate output (`src/devops_cli/k8s/volume_move.py:252-258`). pv-migrate 3.9.0 writes the reason of a failed strategy in the block `Why the <strategy> strategy failed:`, and then writes `What the cluster reported:` with the pod states. The 400-character tail drops the reason, and the command keeps the full output in no other place. The operator sees only pod states and `no strategy could complete the migration`. Two moves of a Loki claim failed this way on 2026-12-10 (dan-petty/homelab#1185), and the scratch run showed that the API server refused the NetworkPolicy objects of the pv-migrate chart (#9333).

## What Changes

- The error of a failed pv-migrate copy holds the reason block: the lines from the `Why the <strategy> strategy <status>:` header to the line before `What the cluster reported:`, and the last line of the output.
- The move writes the full pv-migrate output to a file in the move save directory, and the error names that file.
- A failed pv-migrate output with no reason block keeps the last `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters in the error.
- A failed request that does not ask for the tail keeps the first `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters in the error.
- `k8s/README.md` names the reason block and the output file.
- The command prints a different message and writes a file, so a consumer observes the change. The change carries a spec delta.
- No internal code is deleted. The single slice `detail[-limit:]` becomes a helper that selects the detail, and the message table gets two new messages.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `local-path-volume-placement`: four ADDED requirements, for the reason block, the full output file, the fallback to the tail and the start of a non-tail error; and one MODIFIED requirement, "The undo of a stopped copy removes the objects of pv-migrate", because its "A failed copy" scenario now says the error holds the reason block and names the output file.

## Impact

- Code: `src/devops_cli/k8s/volume_move.py` (the detail selection, the output file and the pv-migrate call), `src/devops_cli/lang/en/messages.py` (two messages) and `src/devops_cli/config/defaults.py` (the comment of the constant).
- Tests: `tests/k8s/test_k8s_volume_move.py`.
- Documents: `k8s/README.md`, and `docs/commands/k8s.md` when `uv run devops docs generate` changes it.
- No dependency and no manifest.

## Feasibility

- The installed pv-migrate is 3.9.0: `pv-migrate --version` prints `pv-migrate version 3.9.0 (commit: 96a10b5...)`. The source at tag `v3.9.0` writes the header at `internal/migrator/outcome.go:153` (`Why the %s strategy %s:`), the diagnostics header at `:210` (`What the cluster reported:`), and the final failure line at `cmd/pv-migrate/main.go:62`. The binary holds the same strings (`grep -a`).
- The current `_run` keeps `detail[-limit:]` with `limit = DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` (400, `src/devops_cli/config/defaults.py:1317`) when `tail=True` (`src/devops_cli/k8s/volume_move.py:252-258`). The only `tail=True` caller is `_run_pv_migrate` (`:1523-1526`), and `_MoveRun.save_dir` (`:1310`) is the data directory `k8s/volume-move` (`src/devops_cli/commands/k8s/volume.py:301`).
- The issue's scratch run gives 3681 characters of output, and the reason block starts 1884 characters before the end. The 400-character tail drops the block.
- The test fake returns 40 progress lines and a final line, with no reason block (`tests/k8s/test_k8s_volume_move.py:494-497`). The fallback keeps the result of the existing test `test_a_failed_copy_names_the_end_of_the_output_of_pv_migrate` (`:1657-1666`).

## Existing Tool Considered

pv-migrate 3.9.0 (Apache-2.0, last activity 2026-12-12) is the open, maintained tool that the command already uses. The alternatives check of the issue records the verdict `in-use`: the tool holds the reason in its text output, but it gives no compact reason-only error and no option to save the output to a file. The change builds the selection of the reason and the output file in `src/devops_cli/k8s/volume_move.py`: about 40 lines and their tests, about 5,000 tokens and 2 hours to build, keep and fix, as the Proposed design of the issue states. The text block is the format that the operator sees; `design.md` records the `--log-format json` alternative with the evidence that rejected it.

This change fits one pull request.

## Dependencies

None.
