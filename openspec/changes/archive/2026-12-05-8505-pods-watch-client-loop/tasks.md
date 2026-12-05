# Tasks

## 1. Pod watch through the client's Watch loop

Kind: behavior.

- [x] 1.1 Add the tests of `watch_pods` to `tests/k8s/test_k8s_service.py` (events, no timeout key, bookmark resume, second 410) and `test_watching_pods_sends_no_timeout_and_asks_for_bookmarks` to `tests/commands/k8s/test_k8s.py`, with the `cluster` fixture.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_service.py tests/commands/k8s/test_k8s.py`
- [x] 1.2 Add `KubernetesService.watch_pods` and change `_stream_pods_watch` to use it. Point the contract test of the pod watch at `watch_pods`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_kubernetes_contract.py tests/commands/k8s/test_k8s.py`

## 2. Delete the informer

Kind: refactor that deletes code.

- [x] 2.1 Delete `k8s/informer.py`, its export, its 12 tests, `K8sInformerState`, `CONST_K8S_EVENT_ERROR`, `CONST_K8S_INFORMER_EVENTS` and the 6 informer defaults.
  - Verification: `$ ! git grep -n "ResourceInformer\|K8S_INFORMER\|K8S_STREAM_TIMEOUT\|K8sInformerState" -- src tests`

## 3. MCP tool and documents

Kind: documents.

- [x] 3.1 Deny `watch` and `interval` for the `k8s_pods` tool, change the help text of `--watch`, and regenerate the documents and the listing snapshot.
  - Verification: `$ uv run devops docs generate --check`
- [x] 3.2 Edit the Purpose line of `openspec/specs/k8s-informer/spec.md`, because a delta does not change a Purpose that exists.
  - Verification: `$ uv run devops openspec check`

## Workflow follow-up

- The option `--interval` of `devops k8s pods` stays: the command does not read it. Issue #8561 tracks it.

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
