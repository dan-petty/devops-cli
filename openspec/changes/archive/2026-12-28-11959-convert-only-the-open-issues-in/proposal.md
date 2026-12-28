# Proposal: #11959

## Why

The stage selection converts every issue of the repository to an `Item`, open and closed, and then keeps only the open ones. `_open_items` in `src/devops_cli/roadmap/stage/stage.py:366-370` calls `store.items()` and filters on `GitHubState.OPEN`, although the store already has `RoadmapStore.open_items()` (`src/devops_cli/roadmap/stores/store.py:1728-1731`), which selects the open issues before it converts them (`src/devops_cli/roadmap/stores/github_store.py:1433-1435`). The repository has about 5,200 issues and 45 open issues, so this converts more than 99% unused items. The issue reports that one `devops roadmap explain` command calls `_open_items` three times: once through the stage selection (`select_stageable`) and twice through the two implement passes (`named_items`). Its profile reports 5 calls of `items()`, 25,906 calls of `item_of` and 15.9 s of 62.4 s under the profiler for the 3 `_open_items` calls.

## What Changes

- Change `_open_items` in `src/devops_cli/roadmap/stage/stage.py` to sort `store.open_items()` with `priority_order`. The result is the same as before: open items only, highest priority first, then the lowest issue number.
- Add a test in `tests/roadmap/stage/test_roadmap_stage_selection.py` that gives `named_items` a store with open and closed items, makes `store.items()` raise an error, and asserts that the returned items and their order are the same as before. The test fails when `_open_items` reads `store.items()`.
- Keep the other `store.items()` calls unchanged. The stage and implement judges and the cleanup reads of the stage round need closed items, so they stay on `store.items()`.
- The change alters no behavior a consumer observes: the selected items, their order, the command output and all messages stay the same. It is an internal performance refactor, so it has no spec delta and sets `skip_specs: true`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Source: `src/devops_cli/roadmap/stage/stage.py` (`_open_items`).
- Tests: `tests/roadmap/stage/test_roadmap_stage_selection.py`.
- No change to `RoadmapStore`, `GitHubRoadmapStore.open_items()`, `priority_order`, `named_items`, `unmatched_items`, `select_stageable`, commands, messages, settings, manifests or dependencies.
- `devops roadmap explain` reads the open list through `open_items()` in the three selection calls, and keeps 2 calls of `store.items()` in `github_store.py`, from the judges that need closed items.

## Feasibility

**Premise verdict:** holds

- `_open_items` filters `store.items()` on `GitHubState.OPEN` (`src/devops_cli/roadmap/stage/stage.py:366-370`). `named_items` (`:373-375`), `unmatched_items` (`:391-396`) and `select_stageable` (`:737`) call it.
- `devops roadmap explain` reaches `_open_items` 3 times: once from `_stage_verdict` through `read_stage_selection` and `select_stageable` (`src/devops_cli/roadmap/explain.py:147-176`; `src/devops_cli/roadmap/stage/stage.py:1325-1372`), and twice from `_implement_verdict` through `plan_implement` and `_walk_passes`, which loops over the two default implement efforts `low` and `medium` (`src/devops_cli/roadmap/explain.py:192-217`; `src/devops_cli/roadmap/implement/implement.py:645-663`; `src/devops_cli/config/defaults.py:1081`).
- `RoadmapStore` declares `open_items()` with the contract that it reads the open issues only (`src/devops_cli/roadmap/stores/store.py:1728-1731`). `GitHubRoadmapStore.open_items()` selects from `open_issues()`, whose `_incremental is None` branch reads `state=open` (`src/devops_cli/roadmap/stores/github_store.py:1424-1435`). `InMemoryRoadmapStore.open_items()` selects open, non-pull-request issues (`tests/support/fakes/roadmap_store.py:1155-1161`).
- The profile numbers in the issue body are issue data from a live GitHub repository. This checkout confirms the call graph and the existing method, but it has no live `devops roadmap explain 8396` run and does not re-measure the profile. The post-merge check reads the profile on the released command.
- The 2 other `store.items()` calls stay: `_Judge._items` in `src/devops_cli/roadmap/stage/stage.py:538-540` and `src/devops_cli/roadmap/implement/implement.py:391-393` reads every item, open and closed, for titles that a body names and the dependency graph. `_items_of` and the stage cleanup reads also need closed items (`src/devops_cli/roadmap/stage/stage.py:1213-1257,1279-1290`).
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check in the issue records the verdict `none`. No external tool is necessary: the change replaces one internal call with `RoadmapStore.open_items()`, which the store already provides (`src/devops_cli/roadmap/stores/store.py:1728`). The change builds no reusable tool or library. The new test uses the existing `InMemoryRoadmapStore` fake and its `_seed` helper. Cost to build: about 8,000 tokens; to keep and fix: about 2,000 tokens; elapsed time: about 30 minutes. Internal code deleted: none; `_open_items` keeps its one-line body with `open_items()` in place of `items()` and the state filter.
