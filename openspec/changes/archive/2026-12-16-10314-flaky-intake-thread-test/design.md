# Design

## Decisions

- **One portal for the whole test.** `with TestClient(app) as client` keeps one loop thread alive from the POST to the GET. A thread id is unique among live threads, so the id of the worker that ran the create cannot equal the id of the live loop thread.
- **The id is read inside the block.** The GET runs on the same loop as the POST.

## Rejected alternatives

- **Record the loop thread id in a middleware of the same request.** It needs more test code for the same result.
- **Compare thread names, not ids.** The thread names of the portal and of the pool follow the library, so the check would depend on them.
- **Retry the test.** It hides a wrong comparison.
