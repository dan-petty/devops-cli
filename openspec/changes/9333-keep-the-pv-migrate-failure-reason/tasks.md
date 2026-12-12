# Tasks

## 1. Keep the pv-migrate reason and the full output

Kind: behavior. Reads: `src/devops_cli/k8s/volume_move.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/defaults.py`, `tests/k8s/test_k8s_volume_move.py`. Changes: `src/devops_cli/k8s/volume_move.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/defaults.py`, `tests/k8s/test_k8s_volume_move.py`.

- [ ] 1.1 Write the failing tests in `tests/k8s/test_k8s_volume_move.py`. Add a module-level recorded pv-migrate 3.9.0 failure output whose reason block starts more than 400 characters before the end: progress lines, a blank line, `Why the clusterip strategy failed:`, the indented NetworkPolicy admission reason, a blank line, `What the cluster reported:`, the pod states, and the final `ERR Migration failed error="no strategy could complete the migration"` line. Name the tests `test_a_failed_copy_keeps_the_reason_block`, `test_a_failed_copy_saves_the_full_output`, `test_a_failed_copy_without_a_reason_block_keeps_the_tail`, `test_a_failed_copy_that_cannot_save_the_output_keeps_the_reason` and `test_a_non_tail_failure_keeps_the_start`. The cases: the `VolumeMoveError` message holds the header, the reason lines and the last line, and not the first progress line; the file in `tmp_path` holds the full output, and the message names it; a failure with no reason block keeps the last `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters in the message and still writes the full output; a failure whose `detail_path` is under a regular file keeps the reason and names the path with the write reason; a `_run` call with `tail=False` and more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters keeps the first `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_volume_move.py`
- [ ] 1.2 Add `_PV_MIGRATE_REASON_START`, `_PV_MIGRATE_REASON_END`, `_pv_migrate_failure_detail` and `_pv_migrate_output_path` to `src/devops_cli/k8s/volume_move.py`; add `detail_path` to `_run`; write the full output and choose the message; pass the path from `_run_pv_migrate` with the label `copy` or `cleanup`; add `volume_move_request_failed_saved` and `volume_move_request_failed_unsaved` to `src/devops_cli/lang/en/messages.py`; change the comment of `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` in `src/devops_cli/config/defaults.py`; and name the reason block and the output file in the docstring of `_run` and the module docstring
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_volume_move.py`
- [ ] 1.3 Regenerate the command reference after the change of `src/devops_cli/lang/en/messages.py`. The messages are not part of the help of a command, so the command writes the same pages; commit a page when the command changes it
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Documents

Kind: documents. Reads: `k8s/README.md`. Changes: `k8s/README.md`.

- [ ] 2.1 Update `k8s/README.md`: in step 4 (`:164`) and the failure paragraph (`:170`), say that a failed pv-migrate copy keeps the reason block of its output in the error, names the last line, and writes the full output to a file in the data directory `k8s/volume-move`. Name the block `Why the <strategy> strategy <status>:` and the file
  - Verification: `$ uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9333-keep-the-pv-migrate-failure-reason`.
- Pending an agent: run `uv run pytest -n 4 tests/k8s/test_k8s_volume_move.py -k "reason_block or full_output"` on the merged tree and post the result in one comment on #9333. The result is the number of passed tests, and the message of the failed copy holds `Why the clusterip strategy failed:` and the name of the file that holds the full output.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
