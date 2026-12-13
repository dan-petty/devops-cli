# Design

## Context

See `proposal.md` - Why. `_run` (`src/devops_cli/k8s/volume_move.py:231-258`) runs every kubectl and pv-migrate request. On a non-zero code it builds `detail` from `result.stderr or result.stdout`, strips it, and keeps `detail[-400:]` when `tail=True`, or `detail[:400]` otherwise. The only `tail=True` caller is `_run_pv_migrate` (`:1523-1526`), for the copy and the cleanup. The move already has a data directory for the saved claim (`_save_claim`, `:1291-1302`; `_MoveRun.save_dir`, `:1310`).

pv-migrate 3.9.0 writes its failure summary on stderr (`internal/app/migrate.go:124` sets `writer := os.Stderr`). For one strategy, `internal/migrator/outcome.go:143-157` writes a blank line, the bold line `Why the <strategy> <failed|declined>:`, and each line of the reason with an indent of two spaces. Then `writeDiagnosticsBlocks` (`:200-217`) writes a blank line, `What the cluster reported:` and the diagnostics of each outcome that reached the cluster. `cmd/pv-migrate/main.go:53-64` then logs the final line `Migration failed error="..."`, or `Migration failed: ...`.

## Goals / Non-Goals

**Goals:**

- Keep the reason block and the last line of a failed pv-migrate copy in the error.
- Keep the full output in a file under the move save directory.
- Keep the fallback to the tail and the start of a non-tail error.

**Non-Goals:**

- Change the pv-migrate log format.
- Parse the pod diagnostics.
- Cut the reason block to a fixed length.

## Decisions

### Decision 1: Select the detail from the markers of the output

`_run` gets the helper `_pv_migrate_failure_detail(output: str) -> str`. It returns the reason block and the last line, or `output[-DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS:]` when the block is absent. The block starts at the first line whose stripped text starts with `Why the `, holds ` strategy ` and ends with `:`. It ends at the next line whose stripped text is `What the cluster reported:`. The helper removes the trailing blank lines of the block. The last line is the last non-empty line of the whole output. A `tail=True` call uses the helper; a `tail=False` call keeps `output[:DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS]`.

The markers are stable in 3.9.0: `internal/migrator/outcome.go:153` and `:210`, and the 3.9.0 binary holds `Why the %s strategy %s:` and `What the cluster reported:`.

### Decision 2: Write the full output to a file that the call names

`_run` gets `detail_path: Path | None = None`. When a `tail=True` call fails and has a path, `_run` creates the parent folder with `mkdir(parents=True, exist_ok=True)`, writes `result.stderr or result.stdout` to the path with `encoding="utf-8"`, and the message names the path. A `tail=False` call keeps the start and writes no file, even with a path. `_MoveRun` gives the path: `<save_dir>/<namespace>-<claim>-pv-migrate-<label>-<operation>.log`, with the label `copy` for the copy and `cleanup` for the cleanup. The operation id is unique per run (`_MoveRun.operation`, `:1316-1318`), so two files of one run do not collide.

### Decision 3: A write failure does not hide the pv-migrate failure

If the file write fails, the error still holds the reason block and the last line. The message names the path and the reason of the write failure. The undo runs as before. The messages in `src/devops_cli/lang/en/messages.py` are:

```text
volume_move_request_failed_saved: "`{request}` exited {code}: {detail} The full output is in {path}."
volume_move_request_failed_unsaved: "`{request}` exited {code}: {detail} The full output could not be saved to {path}: {reason}."
```

### Decision 4: The non-tail behavior stays

The kubectl calls pass no detail path and keep `output[:DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS]`. A test calls `_run` with a long failure to prove it.

### Decision 5: The comment of the constant names both tools

The comment of `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` (`src/devops_cli/config/defaults.py:1317`) changes from "kubectl's error output" to "kubectl's or pv-migrate's error output".

## Rejected alternatives

- **Keep the reason block only, with no file.** The issue offers this. The block drops the pod states and the other lines, and the full output is in no other place (`src/devops_cli/k8s/volume_move.py:252-258`). The file keeps them.
- **Keep the full output file only.** The operator must open another file to see the reason, and the acceptance criteria ask the error to hold the block.
- **Raise `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS`.** The issue's scratch run has a reason block 1884 characters before the end of a 3681-character output. A larger limit still cuts a longer output. The constant also sets the start of each kubectl message (`src/devops_cli/k8s/volume_move.py:289`), so a larger value changes those messages too.
- **Use `--log-format json`.** pv-migrate 3.9.0 puts the reason in the `error` attribute of the `Strategy did not complete the migration` record when `StructuredLogs` is set (`internal/migrator/outcome.go:113-132`). The text summary is a separate plain-text block on the same stream (`writeSummary`, `outcome.go:143-157`), and the acceptance criteria ask for that text block and its last line. The change keeps the text format.

## Risks / Trade-offs

- **pv-migrate changes the block wording** -> the helper finds no block, keeps the tail, and the file still holds the full output. The test uses a recorded 3.9.0 output.
- **The reason block is long** -> the error message is long. The file holds the full output, and the reason is the text that the operator needs.
- **The data directory is not writable** -> the error still holds the reason and names the path with the write reason.
- **The output file holds pod and namespace names** -> the file is under the local data directory, next to the saved claim (`src/devops_cli/commands/k8s/volume.py:301`), and it is not in git. The error message passes through `mask_secrets` (`DevOpsCLIError.__init__`).

## Open Questions

None.
