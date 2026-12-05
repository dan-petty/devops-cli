# Design

## Decisions

- **No `timeout_seconds` key by default.** `Watch.stream` turns its resume loop off when the key is in the call, also when the value is None. `watch_pods` builds the call arguments and adds the key only for a caller that gives a value.
- **Bookmarks on, not yielded.** `allow_watch_bookmarks=True` makes the server send a BOOKMARK event, and `Watch` reads its resourceVersion so that a resume does not start from an old version. `watch_pods` yields only ADDED, MODIFIED and DELETED events.
- **A `Generator`, closed in a `finally` block.** The caller closes the watch with `contextlib.closing`, which mypy accepts only for a type with `close()`. The inner `Watch.stream` generator is closed in a `finally` block, so Ctrl+C releases the response.
- **One error type.** The first request, each resume and a second 410 in a row raise inside the iteration. `watch_pods` raises `KubernetesContextError` with the masked text, as `list_pods` does.
- **The MCP tool does not publish `watch` and `interval`.** A tool call with `watch` runs until Ctrl+C and never returns.

## Rejected alternatives

- **Keep the informer and drop the default timeout.** The informer holds a second 410 check that never runs, because `Watch` raises on an ERROR event (`watch.py:234-247`), and a thread that only tests start (`git grep -n "\.start(" src/devops_cli` shows no caller). Keeping it keeps 253 lines of code that a command does not use.
- **Resume in the command with a `while True` loop and its own resourceVersion.** `Watch` already resumes from the last version (`watch.py:262-263`), so the loop would copy it.
