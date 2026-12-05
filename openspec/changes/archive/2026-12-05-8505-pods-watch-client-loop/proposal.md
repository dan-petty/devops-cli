# Proposal: #8505

## Why

`devops k8s pods --watch` stops after 300 s. It prints no message and exits with code 0 (#8505). `_stream_pods_watch` iterated `ResourceInformer.stream_events()`, and that method sent `timeout_seconds=300` by default. In kubernetes 37.0.3, `Watch.stream` sets `disable_retries = ('timeout_seconds' in kwargs)` (`watch.py:213-215`) and then stops after one response (`watch.py:267-268`). Thus the key turns off the resume loop of the client.

The informer also copied logic that `Watch` has. Its own 410 check never ran, because `Watch` raises `ApiException` for an ERROR event and does not yield it (`watch.py:234-247`). Its background thread, with the tenacity backoff and the relist on 410, was never started by a command: only tests called `start()`.

## What Changes

- `KubernetesService.watch_pods(namespace, label_selector, all_namespaces, context, timeout_seconds)` returns a `Generator[K8sEvent]` through `kubernetes.watch.Watch`. It sends `allow_watch_bookmarks=True`, and it sends `timeout_seconds` only when the caller gives a value. It yields one event for each ADDED, MODIFIED or DELETED event, with the status that `PodInfo.from_pod` gives, and no BOOKMARK event.
- `devops k8s pods --watch` runs until Ctrl+C. When the server ends a stream, `Watch` continues from the last resourceVersion. A second 410 Gone in a row, and any other error of the stream, ends the command through a `KubernetesContextError`.
- `k8s/informer.py`, its export, `K8sInformerState`, `CONST_K8S_EVENT_ERROR`, `CONST_K8S_INFORMER_EVENTS` and the 6 informer defaults are deleted, with the 12 tests of the informer.
- The `k8s_pods` MCP tool loses its `watch` and `interval` parameters, because a tool call with `watch` does not return, and the command does not read `interval`.
- The help text of `--watch` says that the command streams events.
- The watch of a pod is observable, so the change has a spec delta in `k8s-informer`. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-informer`: the pod watch of `KubernetesService` replaces the informer. One requirement is renamed and modified, one is added, and the backoff and relist requirements are removed.

## Impact

- `src/devops_cli/k8s/service.py`, `src/devops_cli/commands/k8s/diagnostics.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/models/k8s.py`, `src/devops_cli/k8s/__init__.py`, `src/devops_cli/config/constants.py` and `src/devops_cli/config/defaults.py`.
- `docs/commands/k8s.md`, `docs/MCP_TOOLS.md` and the listing snapshot of the MCP tools.
- The tests use the `cluster` fixture (`FakeCluster`) and the contract suite with the real client. They patch no devops-cli name.

## Feasibility

- Library source of kubernetes 37.0.3 (pinned in `pyproject.toml`): `watch.py:213-215` sets `disable_retries` from the presence of the key, `watch.py:234-247` raises `ApiException` for an ERROR event, `watch.py:146-152` reads the resourceVersion of a BOOKMARK event and `watch.py:262-265` resumes from the last version or stops.
- `git grep -n "\.start(" src/devops_cli/k8s` before the change found no caller of `ResourceInformer.start`.
- The new tests fail on the base: the four `watch_pods` tests fail with `AttributeError`, and `test_watching_pods_sends_no_timeout_and_asks_for_bookmarks` fails because the call does not send `allow_watch_bookmarks`.

## Existing Tool Considered

`kubernetes.watch.Watch` is the tool. It is part of the pinned client, so the change adds no dependency. It replaces the thread, the backoff and the relist of the informer. The change adds one method of about 25 lines and an event filter.
