# Proposal: Fix the flaky thread test of the intake unit router

## Why

The test `test_router_creates_the_unit_off_the_event_loop` failed on `main` at commit 4d3d2d377 with `assert (202, False) == (202, True)` (#10314, run 49804324505), and the failure made `Tests & Coverage`, `Tests on Main` and the release pull request red.

## What Changes

- `tests/roadmap/test_roadmap_intake_pod.py`: the test holds one `TestClient` portal open with a `with` block, and reads the event loop thread id inside it.
- `skip_specs: true`: the change alters no behavior that a consumer observes.

## Capabilities

None.

## Impact

The test no longer fails at random. It still fails when the create runs on the event loop thread.

## Feasibility

The premise was confirmed on 2026-12-16 with a probe of 300 repeats: `TestClient(app)` with no `with` block gave 1 equal pair of worker thread id and later loop thread id, and the `with` form gave 0. The probe used `starlette` 1.10.0. Without the `with` block, `TestClient._portal_factory` starts a new blocking portal, and so a new loop thread, for each request.

## Existing Tool Considered

Starlette documents the `with TestClient(app)` form to keep one portal for several requests. The change adds no tool and no code in `src/`.
