# Proposal: The Service onboard round sends no Qdrant read

## Why

Issue #9277. Row 15 (RAG) of the Service onboard round reads Qdrant with no API key. Qdrant refuses each read with HTTP 401. The row then returns `NOT_READABLE` with `informs_only=True`, and `_actionable_rows` keeps an informs-only row only when it is `PENDING`, `MISSING` or `INVALID`. So the row never gets to the onboarding issue, and the Service writes no log line for it. Each round sends about 9 to 11 requests that Qdrant refuses: Loki showed 61 such lines on `devops_rag/points/count` in the 24 h before 2026-12-10T00:22Z.

The Service holds no Qdrant key by design (#6518). Thus row 15 can never pass in the Service.

## What Changes

- `ONBOARD_CHECK_ROWS` in `src/devops_cli/github/onboard/service_onboard.py` holds rows 2 to 10, 12 and 16. Row 15 is not in it. The comment above the constant names these rows and gives the reason that row 15 stays out.
- The check pass and the re-read of the Service round thus send no Qdrant request. The write pass reads only rows 8 and 9 (`ONBOARD_WRITE_ROWS`), as before.
- `devops repos onboard` keeps row 15: `src/devops_cli/github/onboard/run.py` still registers `rag_row`, so a person who holds the key still gets the row.
- `docs/repos/onboard.md` names rows 2 to 10, 12 and 16 for the Service round, and tells that the alert `RagIngestBehind` reports a late ingest.

The requests that the Service sends are a behavior that a consumer observes (the Qdrant access log), so the change carries a spec delta in `repos-onboard/service`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/service`: the Service onboard round sends no Qdrant request.

## Impact

- `src/devops_cli/github/onboard/service_onboard.py`: one entry less in `ONBOARD_CHECK_ROWS`, and its comment.
- `tests/github/onboard/test_service_onboard.py`: one test of a round with the write pass.
- `docs/repos/onboard.md`: the row list of the Service round.
- The onboarding issue loses no row that it shows now, because row 15 never got to it. The Service no longer compares the point count and the visibility of the points with GitHub. The alert `RagIngestBehind` (`k8s/devops/monitoring/prometheus-rules-values.yaml`) still reports, by `repo`, a repository whose last successful ingest is late.
- No manifest, Secret, setting or command changes.

## One Pull Request

The change fits one pull request: one constant, one test and one paragraph of a document.

## Feasibility

Confirmed on main at `9151c3ef6` (version 0.324.2) against the source:

- `src/devops_cli/github/onboard/service_onboard.py:52`: `ONBOARD_CHECK_ROWS` holds 15. `_run_with_workdir` gives it to the check pass as `only=`, and `_apply_and_recheck` runs the check pass again after a write pass.
- `src/devops_cli/github/onboard/run.py:321` registers `rag_row` for row 15. `src/devops_cli/github/onboard/service_rows.py` reads the client with `resolve_qdrant_client` and calls `count_points`.
- `src/devops_cli/k8s/cluster_secrets.py:775-777`: the runner pod and the roadmap Service do not hold the key (#6518). `k8s/devops/roadmap-service/deployment.yaml` has no `DEVOPS_CLI_QDRANT_API_KEY` entry and no `envFrom`.

The new test of group 1 failed on that commit. The fake Qdrant client of the harness recorded 6 calls in one round, the first `('count_points', ('devops_rag',), {'filter_payload': {'project_name': 'example-org/app', 'category': 'code'}})`.

## Existing Tool Considered

The alternatives check of the issue ran 4 searches and found no tool that replaces the row. The need is a report of a repository whose RAG index stops. The alert `RagIngestBehind` of the kube-prometheus rules of this repository already covers it. The alert reads `devops_cli_rag_ingest_last_success_timestamp_seconds` by `repo`. The change builds no code and adds no dependency: it removes one entry of a set.

The change deletes no internal code. `rag_row` stays for the interactive command.
