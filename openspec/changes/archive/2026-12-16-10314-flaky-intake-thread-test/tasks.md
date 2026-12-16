# Tasks

## 1. Test

- [x] 1.1 In `tests/roadmap/test_roadmap_intake_pod.py`, run the POST and the GET of the test inside `with TestClient(app) as client`.
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_intake_pod.py`
- [x] 1.2 Prove that the test still guards the behavior: with the `run_in_threadpool` call of `_route` in `src/devops_cli/server/routes/webhooks.py` replaced by a direct call, the test fails. The command restores the file.
  - Verification: `$ f=src/devops_cli/server/routes/webhooks.py && cp $f /tmp/webhooks.orig && sed -i 's/return await run_in_threadpool(_route, /return _route(/' $f && ! uv run pytest -q -n 0 tests/roadmap/test_roadmap_intake_pod.py::test_router_creates_the_unit_off_the_event_loop; r=$?; cp /tmp/webhooks.orig $f; exit $r`

## 2. Documents

- [x] 2.1 Check the documents and the change.
  - Verification: `$ uv run devops docs check && openspec validate 10314-flaky-intake-thread-test --strict`
