# Design: Phased review runner Job (#7426)

## Phase split
- Reuse `RunPhase`, `RunFolders`, `require_runner`, and `require_agent_runner` from `roadmap/phases/`.
- `prepare` (`require_runner`, read-only `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`): runs guards, reads facts (`read_facts`), evaluates rules (`rule_judgement`), clones the repository into `work/` (`clone_branch` with `authors=False`), writes `state/state.json` and (when the model must decide) `work/input.json`, and prints one JSON result line.
- `agent` (`require_agent_runner`, no GitHub App key or token): reads `work/input.json`, invokes `ReviewJudge`, writes `out/verdict.json` and `out/summary.json`, and prints one JSON result line (or exits 0 with no work when `work/input.json` is absent).
- `publish` (`require_runner`, `publish_token_permissions(workflows=False)`): mounts `--work` and `--work/state` read-only, reads `state/state.json` and `out/verdict.json` as data via `read_run_file` / `read_output`, reconstructs model verdicts with `model_judgement` against `state.files`, and calls `write_verdict` (or `_wait` / `_capped` / plan report).
- Outside a runner, `require_runner` / `require_agent_runner` failures write one JSON result line (`result: "stopped"`) with the stop reason, log the error, and exit 1.

## Launcher and watch integration
- `review_row.py` defines `ReviewDue`, `ReviewRound`, `review_job_name`, `review_args`, `review_unit`, and `run_review_round`.
- Job name is `review-<pull>-<head>` (at most 63 characters). A 409 (`ClusterJobExistsError`) is recorded in `existed` and included in `started`.
- `review_args` builds `roadmap step review --repo <repo> --pull <pull> --head <head>` plus `--confirm` only in mode `on`; `build_job` appends `--phase <container name> --work /run/roadmap` to `prepare`, `agent`, and `publish`.
- `watch_row.py` adds `review_head: str | None = None` to `WatchLedgerEntry` and `reviews: ReviewRound` to `WatchRoundResult`. In mode `plan`, `run_review_round` skips pulls whose `entry.review_head == due.head`, records `entry.review_head = due.head` after a start, and `watch_round` persists the updated ledger.
- `ServiceRow.REVIEW` uses `_CODE_WRITE_PERMISSIONS` in `ROW_TOKEN_PERMISSIONS`, registers `REVIEW_COMPONENT` in `MODEL_COMPONENTS`, and adds a probe unit in `job_probe.py`.
