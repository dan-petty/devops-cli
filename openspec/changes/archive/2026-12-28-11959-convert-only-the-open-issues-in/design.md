# Design

## Context

See `proposal.md` - Why. `_open_items` is the one place that turns a store into the sorted open-item list of the stage selection (`src/devops_cli/roadmap/stage/stage.py:366-370`). The three callers are `named_items`, `unmatched_items` and `select_stageable`. The store protocol already declares `open_items()` as the read of the open items only (`src/devops_cli/roadmap/stores/store.py:1728-1731`), and both implementations provide it: `GitHubRoadmapStore.open_items()` selects from the `state=open` listing (`src/devops_cli/roadmap/stores/github_store.py:1424-1435`), and `InMemoryRoadmapStore.open_items()` selects the open issues before conversion (`tests/support/fakes/roadmap_store.py:1155-1161`). The selection order is `priority_order`: priority rank first, then the lowest issue number (`src/devops_cli/roadmap/stage/stage.py:679-683`).

## Goals / Non-Goals

**Goals:**

- Read the open item list through `store.open_items()` before conversion.
- Keep the same result and order: open items only, highest priority first, then lowest issue number.
- Prove with a test that `named_items` does not read `store.items()` and still preserves the result and order.

**Non-Goals:**

- Change `priority_order`, the selection filters, the stage or implement rules, or any command output.
- Change `RoadmapStore`, `GitHubRoadmapStore.open_items()` or the in-memory fake.
- Replace the `store.items()` reads that need closed items: `_Judge._items` in the stage and implement modules (`src/devops_cli/roadmap/stage/stage.py:538-540`, `src/devops_cli/roadmap/implement/implement.py:391-393`), `_items_of` (`src/devops_cli/roadmap/stage/stage.py:1213-1216`) and the cleanup reads (`src/devops_cli/roadmap/stage/stage.py:1256,1287`).

## Decisions

### D1: Replace the `items()` filter with `open_items()` and keep the sort

In `_open_items`, return `sorted(store.open_items(), key=priority_order)`. `open_items()` already returns only open items, so the generator over `store.items()` and the `item.state is GitHubState.OPEN` filter go away. `priority_order` stays the same, so the sort is unchanged: highest priority first, then the lowest issue number. `named_items`, `unmatched_items` and `select_stageable` keep calling `_open_items`, so all three paths use the open listing.

The other `store.items()` calls stay. `_Judge._items` reads every item, open and closed, because a body or a dependency can name a closed item (`src/devops_cli/roadmap/stage/stage.py:538-540`, `src/devops_cli/roadmap/implement/implement.py:391-393`). `_items_of`, `_rejections` and `_resumable_branches` judge closed items during the stage round cleanup (`src/devops_cli/roadmap/stage/stage.py:1213-1216,1256,1287`). The two `store.items()` calls that `devops roadmap explain` keeps come from the stage and implement judges' `_items` properties.

### D2: Test the forbidden `items()` call with the existing in-memory fake

Add one test to `tests/roadmap/stage/test_roadmap_stage_selection.py`. Use the existing `store` fixture, `_seed` helper and `InMemoryRoadmapStore`. Seed open and closed issues with mixed priorities and issue numbers, including two open issues of one priority and a closed issue of a higher priority. Replace `store.items` on the instance with a function that raises `AssertionError`, as an existing test does with `monkeypatch.setattr(store, "items", ...)` (`tests/roadmap/test_roadmap_status_sync.py:753`). Call `named_items(store, StageFilter({}))` and assert the exact list of item numbers: only the open items, in `priority_order` (highest priority first, then the lowest issue number).

On the base this test fails at `store.items()` inside `_open_items`, so it proves that the selection reads `store.open_items()`. After D1 it passes and asserts the same result and order as the old filtering code. The test uses no network, cluster or model.

### D3: Check the callers with targeted tests

The change affects the open-item list of `named_items`, `unmatched_items` and `select_stageable`. Run the stage selection tests, the other stage selection tests, the store tool-issues test that calls `named_items`, and the `explain` tests against the changed helper. The cheaper open listing meets the same `RoadmapStore.open_items()` contract in both implementations, so no production store change is needed.

## Rejected alternatives

- **Keep `store.items()` and filter in `_open_items`.** This is the current code (`src/devops_cli/roadmap/stage/stage.py:366-370`). It converts every issue, including about 5,150 closed issues in the issue's repository (about 5,200 total and 45 open). The issue profile attributes 15.9 s of 62.4 s and 25,906 `item_of` calls to the 3 `_open_items` calls. The store already has the open listing, so the filter has no benefit.
- **Add a new open-item method or cache to the store.** `RoadmapStore.open_items()` already exists in the protocol (`src/devops_cli/roadmap/stores/store.py:1728-1731`), and both `GitHubRoadmapStore` (`src/devops_cli/roadmap/stores/github_store.py:1433-1435`) and `InMemoryRoadmapStore` (`tests/support/fakes/roadmap_store.py:1160-1162`) implement it. A new method or cache would change the store contract and duplicate the open listing.
- **Read `store.open_items()` in the other `store.items()` call sites.** The stage and implement judges' `_items` and the stage cleanup paths need closed items: their docstrings say "Every Item, open and closed" (`src/devops_cli/roadmap/stage/stage.py:538-540`, `src/devops_cli/roadmap/stage/stage.py:1213-1216`; `src/devops_cli/roadmap/implement/implement.py:391-393`). The issue also states that these two calls stay. Changing them would drop closed items from dependency and title checks.
- **Write a spec delta for the new requirement text in the refined issue.** The selection result and order do not change and no command, message or manifest behavior changes. The repository `openspec/config.yaml` requires `skip_specs: true` for a behavior-preserving refactor, and a spec requirement for an internal store-method call would not describe observable behavior. The proof is the failing-then-passing test and the post-merge profile check.

## Risks / Trade-offs

- A store that does not honor the `open_items()` contract would return a different list. Both implementations select only open issues (`src/devops_cli/roadmap/stores/github_store.py:1424-1435`; `tests/support/fakes/roadmap_store.py:1155-1161`), and the new test asserts that closed items are excluded.
- The issue's profile numbers come from a live GitHub repository. This checkout cannot run `devops roadmap explain 8396` without GitHub access, so the profile result is verified after the merge and release with the command in `tasks.md`.

## Open Questions

None.
