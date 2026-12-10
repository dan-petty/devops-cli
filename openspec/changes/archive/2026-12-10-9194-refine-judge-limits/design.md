# Design

## Decisions

- The review uses `investigate()`, so it has the hooks that count tool calls and the guard that ends the tools near the window. A second agent builder would copy them.
- The limits are 20 requests and 30 tool calls: a review checks a few claims, and the window ends the run before the counts when answers are large.
- The window is the one of the task `refine_review`, as the model of the review comes from that task.
- A stopped review raises `AIClientError` with a message from the catalog. The refine round already records an `AIClientError` as a failed try, so the item stays New and the next round tries again.
- `request_type` and `stage` are keywords of `investigate()` with the old values as defaults, so other callers do not change.

## Rejected alternatives

- Hooks on the bare `build_agent`: this copies the code of `investigate()`.
- Treat a stopped review as a refusal: a stop is no finding, and a refusal feeds the next try with nothing.
