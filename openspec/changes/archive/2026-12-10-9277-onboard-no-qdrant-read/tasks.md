# Tasks

## 1. The Service round reads no Qdrant row

Kind: behavior. Reads: `src/devops_cli/github/onboard/service_onboard.py`, `src/devops_cli/github/onboard/run.py`, `src/devops_cli/github/onboard/service_rows.py`. Changes: `src/devops_cli/github/onboard/service_onboard.py`, `tests/github/onboard/test_service_onboard.py`.

- [x] 1.1 The test `test_a_round_with_the_write_pass_sends_no_qdrant_request` runs `run_onboard_for_repo` on a repository that needs the write pass, and holds that the fake Qdrant client of the seam records no call. It fails first: the fake records 6 calls, the first a `count_points` on `devops_rag`.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_service_onboard.py -k sends_no_qdrant_request`
- [x] 1.2 `ONBOARD_CHECK_ROWS` holds rows 2 to 10, 12 and 16, and its comment names these rows and the reason that row 15 stays out. The tests of row 15 of the interactive command still pass.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_service_onboard.py tests/github/onboard/test_onboard_rows.py`

## 2. Documents

Kind: other (documents). Changes: `docs/repos/onboard.md`.

- [x] 2.1 The section of the Service round in `docs/repos/onboard.md` names rows 2 to 10, 12 and 16, and tells that the round sends no request to Qdrant.
  - Verification: `$ grep -n "rows 2 to 10, 12 and 16" docs/repos/onboard.md`
- [x] 2.2 The comment above `ONBOARD_CHECK_ROWS` names the same rows as the constant and as the document.
  - Verification: `$ grep -n "rows 2 to 10, 12 and 16" src/devops_cli/github/onboard/service_onboard.py`
- [x] 2.3 The documents pass their check.
  - Verification: `$ uv run devops docs check`

## Criteria

- Group 1: A test in `tests/github/onboard/test_service_onboard.py` runs `run_onboard_for_repo` on a repository that needs the write pass, so the round runs the check pass, the write pass and the re-read. The test patches `devops_cli.github.onboard.service_rows.resolve_qdrant_client` with a stub that records each call. The test proves that the round makes no Qdrant call. The test fails on c0dfb56cd.
- Group 1: The tests of row 15 in `tests/github/onboard/test_onboard_rows.py` still pass, for example `test_an_unreadable_store_informs_only` and `test_a_confirmed_run_starts_the_pass_of_an_index_that_is_not_current`. So a person who holds the key still gets row 15 from `devops repos onboard`.
- Group 2: `docs/repos/onboard.md:133` and the comment at `service_onboard.py:50-51` name the same rows as `ONBOARD_CHECK_ROWS`.
- Workflow follow-up: Live check, 24 h after the release is live in Deployment `devops/roadmap-service`: the LogQL query `sum(count_over_time({namespace="llm", container="qdrant"} |= "/points/count" |= "\" 401 " [24h]))` returns 0 or no result. Today it returns about 60. If a line stays, `kube_pod_info{pod_ip="<pod-ip>"}` at its time names a pod that is not `devops/roadmap-service`.

The test of the first criterion reads the record of the fake of the Qdrant seam, and does not patch the string name of a `devops_cli` module (design, Decisions).

## Workflow follow-up

- Pending an agent: after release-please cuts the release and Deployment `devops/roadmap-service` runs its tag, wait 24 h. Then run `kubectl -n logging port-forward svc/loki <port>:3100` and `uv run devops k8s logs --loki-url http://127.0.0.1:<port> -q 'sum(count_over_time({namespace="llm", container="qdrant"} |= "/points/count" |= "\" 401 " [24h]))' --since 24h --metrics`, and post the result in one comment on #9277. The criterion: the query returns 0 or no result. If a line stays, the comment names the pod that `kube_pod_info{pod_ip="<pod-ip>"}` gives at the time of the line, and that pod is not `devops/roadmap-service`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
