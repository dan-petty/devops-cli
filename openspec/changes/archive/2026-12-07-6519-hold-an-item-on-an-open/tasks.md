# Tasks

## 1. The reference form and the reader of Dependencies

- [x] 1.1 Write the failing tests of the Dependencies reader in `tests/roadmap/refine/test_roadmap_refine_dependencies.py`: with `DEVOPS_CLI_SERVICE_REPOS` naming `dan-petty/infra`, a section that holds `dan-petty/infra#7` gives the reference `dan-petty/infra#7` and no bare `7`; a section that holds `acme/other#9` with `acme/other` outside `service.repos` gives no blocker; a section that holds `#12` gives the number `12`. Keep the own-repository cases of the file as they are.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_dependencies.py`
  - The three new cases fail and the own-repository cases pass.
- [x] 1.2 Add `BlockerRef`, `ref_text`, `refs_text` and `own_blockers` to `src/devops_cli/roadmap/refine/refine.py` with the form of the design, and make `_is_reference` (`:1669`), `_sentence_blockers` (`:1638`) and `_block_blockers` (`:1574`) recognize a qualified `owner/name#<n>` reference. Give `body_dependencies` (`:1527`) the parameter `service_repos`, the filter of `_allowed_wait_repos` (`:3216`) and the return type `list[BlockerRef]`, in the order of the section, so a reference of this repository stays a number and a repository outside `service.repos` gives no blocker and no request.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_dependencies.py tests/roadmap/refine/test_roadmap_refine_waits.py`
  - Both files pass, and the own-repository cases of the first one are unchanged.
- [x] 1.3 Narrow the reader of the body in `src/devops_cli/roadmap/consolidate_shortlist.py:174` to the numbers of this repository with `own_blockers`, because its rows are `(kind, number)` of the board of this repository.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/test_roadmap_consolidate_shortlist.py`
  - The file passes, and its rows hold the numbers that they hold today.

## 2. The store and the own-board readers

- [x] 2.1 Write the failing test of the store in `tests/roadmap/stores/test_roadmap_store_contract.py`, beside `test_blocked_by_leaves_out_a_blocker_of_another_repository` (`:1551`): with `DEVOPS_CLI_SERVICE_REPOS` naming `dan-petty/infra`, a blocker whose `repository_url` is `https://api.github.com/repos/dan-petty/infra` gives the reference `dan-petty/infra#<n>` and no bare number; a blocker of `example/other` stays out. Keep the case `:1551` as it is.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/stores/test_roadmap_store_contract.py -k blocked_by`
  - The new case fails, and the case `:1551` passes.
- [x] 2.2 Change `GitHubRoadmapStore.blocked_by` (`src/devops_cli/roadmap/stores/github_store.py:1409`) to the rule of the design: take the repository of `repository_url` from the two path segments after `/repos/`, give the spelling of `service.repos`, and return `owner/name#<n>` for a blocker of another `service.repos` repository, the number for a blocker of this repository or one with no `repository_url`, and nothing for another repository. Give it the parameter `service_repos` with `_allowed_wait_repos` semantics, and change the declaration and the docstring of `src/devops_cli/roadmap/stores/store.py:1690` to `list[int | str]`.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/stores/test_roadmap_store_contract.py -k blocked_by`
  - Both cases pass.
- [x] 2.3 Narrow the own-board readers of the store with `own_blockers`: `src/devops_cli/roadmap/steps/inherit.py:155`, `src/devops_cli/roadmap/resolve.py:410` and `src/devops_cli/roadmap/consolidate_shortlist.py:205`. Each reads the board of this repository, which holds no node for another repository. `src/devops_cli/roadmap/steps/premise.py:291` needs no change: its `issue_references` looks no `#` after a `/`, so a qualified reference names no issue of this board.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/steps/test_roadmap_step_inherit.py tests/roadmap/steps/test_roadmap_step_premise.py tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_consolidate_shortlist.py`
  - The files pass, and a blocker of another repository changes no row of the board of this repository.
- [x] 2.4 Run mypy over `src`, so no reader of the old type stays.
  - Verification: `$ uv run --no-sync pre-commit run mypy --all-files --hook-stage manual`
  - The hook passes.

## 3. The one rule and its cache

- [x] 3.1 Write the failing tests of the shared rule in `tests/roadmap/test_roadmap_blocker_listing.py`: `open_dependency` gives a reason that names `dan-petty/infra#7` while the fake store of `dan-petty/infra` shows it open, and no reason after it closes; a reference to a repository outside `service.repos` gives no reason and the fake store records no call for it; a Dependencies section that names `dan-petty/infra#7` on two lines records one read of that issue.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/test_roadmap_blocker_listing.py`
  - The new cases fail and the cases of this repository pass.
- [x] 3.2 Add `BlockerReads` to `src/devops_cli/roadmap/dependencies.py` with the form of the design, and give `open_blockers` (`:54`), `open_issue_dependencies` (`:107`) and `open_dependency` (`:130`) the parameter `reads`: a `str` reference goes through `reads.is_open`, an `int` through `found` and `tree` as today, and the return type becomes the reference. The reason names each reference through `refs_text` (`:121`), `open_dependency` keeps its `graph` keyword, and `_tracker_entry` (`:160`) keeps the numbers of this repository. A qualified reference with no `reads` gives no blocker and no request.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/test_roadmap_blocker_listing.py tests/roadmap/refine/test_roadmap_dependency_graph.py`
  - Both files pass, and the graph of this repository keeps its edges.
- [x] 3.3 Keep the graph of this repository in `src/devops_cli/roadmap/refine/refine.py`: `_edges_of` (`:1774`) and `DependencyGraph.with_edges` (`:1769`) keep the numbers of a reference list, so `DependencyGraph.of` sends no request and the graph that `:5904` extends holds no node of another repository.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_dependency_graph.py tests/roadmap/refine/test_roadmap_refine_cycle.py`
  - Both files pass, and a graph over an item whose Dependencies section names `dan-petty/infra#7` gives that item no edge.

## 4. Refine

- [x] 4.1 Write the failing test of the blocked step in `tests/roadmap/refine/test_roadmap_refine_blocked.py`: with `DEVOPS_CLI_SERVICE_REPOS` naming `dan-petty/infra`, an item whose Dependencies section names `dan-petty/infra#7`, and a fake store that shows that issue open, the next step is `blocked`, `refine.blocked_by` holds `dan-petty/infra#7`, and no step is `person`; a blocker of this repository stays a bare number in the record.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_blocked.py`
  - The new cases fail and the cases of this repository pass.
- [x] 4.2 Give `src/devops_cli/roadmap/refine/refine.py` the reference through the round: `check_ready` (`:2304`), `next_step_of` (`:2345`) and `RefinedItem.blocked_by` take `BlockerRef`, `_open_dependencies` (`:2330`) reads the `str` references of the body's Dependencies section through the `BlockerReads` of the selection, `render_proposal_section` (`:2950`) takes `repository_dependencies` and writes them with `ref_text`, and the record write (`:6360`) joins the record form of each blocker, which is the bare number of this repository and `owner/name#<n>` of another one.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_blocked.py tests/roadmap/refine/test_roadmap_refine_proposal.py tests/roadmap/refine/test_roadmap_refine_next_step.py`
  - The three files pass, and the proposal section of the item names the reference of another repository.
- [x] 4.3 Write the failing test of the recorded wait in `tests/roadmap/refine/test_roadmap_refine_recorded_wait.py`: an item whose `refine.blocked_by` holds `dan-petty/infra#7` keeps waiting with no model call while the fake store of `dan-petty/infra` shows that issue open, and the round after the close refines the item again; a record that holds `acme/other#9` outside `service.repos` gives no blocker and no call.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_recorded_wait.py`
  - The new cases fail and the cases of this repository pass.
- [x] 4.4 Read the record as references in `src/devops_cli/roadmap/refine/refine.py`: `recorded_blockers` (`:3112`) parses each part with `_parse_issue_ref` and keeps the qualified reference when `_allowed_wait_repos` names its repository; `_blocked_wait_details` (`:3720`) and `_still_waiting` (`:3858`) read the state of such a blocker through the `BlockerReads` of `_Selection` (`:4095`), which `_named_cause_ended` (`:3352`) shares; `_open_blockers` (`:3640`) and `_edges_of` (`:1774`) keep the numbers of this repository.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_recorded_wait.py tests/roadmap/refine/test_roadmap_refine_waits.py tests/roadmap/refine/test_roadmap_refine_person_wait.py`
  - The three files pass, and the read of a repository outside `service.repos` sends no request.

## 5. Stage and implement

- [x] 5.1 Write the failing tests of the two jobs: in `tests/roadmap/stage/test_roadmap_stage_selection.py` and `tests/roadmap/implement/test_roadmap_implement_selection.py`, an item whose Dependencies section names `dan-petty/infra#7` is left out with a reason that names the reference while the fake store of `dan-petty/infra` shows it open, and is taken in the round after it closes.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py`
  - The new cases fail and the cases of this repository pass.
- [x] 5.2 Hold the item in the two jobs: the stage `_Judge` (`src/devops_cli/roadmap/stage/stage.py:541`, `:546`) and the implement `_Judge` (`src/devops_cli/roadmap/implement/implement.py:376`) hold a `BlockerReads` in a `cached_property` beside `_graph`, `_dependency` passes it to `open_dependency`, and `_recorded_blocker` (`:546`) reads a reference of the record and names it with `refs_text`. `_return_blocked` (`src/devops_cli/roadmap/stage/stage.py:1756`) keeps the record form: its blockers come from the premise probe, which names the numbers of this repository only.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py`
  - Both files pass, and the reason of the stage job names `dan-petty/infra#7`.

## 6. The documents

- [x] 6.1 State the rule in `docs/roadmap/refine.md`: replace the sentence of `:36` that an issue of another repository in the Dependencies section names no blocker with the rule of the reference form, and add the one read of each blocker of another repository to the paragraph of the rule at `:24`.
  - Verification: `$ ! git grep -n "another repository in the Dependencies section names no blocker" -- docs/roadmap/refine.md && uv run --no-sync devops docs check`
  - The first command finds no line, and the second reports no finding.
- [x] 6.2 State the rule of the stage job in `docs/roadmap/stage.md:28`: the Dependencies section names a blocker of another `service.repos` repository as `owner/name#<n>`, and an open one holds the item back through the store of that repository.
  - Verification: `$ uv run --no-sync devops docs check`
  - The command exits 0 and reports no finding.
- [x] 6.3 Run the gate over the whole tree.
  - Verification: `$ make lint`
  - The command exits 0, including `openspec validate --all --strict` and mypy.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- Pending an agent: after the merge, run `uv run --no-sync pytest -n 4 tests/roadmap/refine tests/roadmap/test_roadmap_blocker_listing.py tests/roadmap/stores/test_roadmap_store_contract.py tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py` on `origin/main`, and post in one comment on the item that it exits 0, or the output that it printed instead.
- Pending an agent: after the change is archived, run `! git grep -n "cross-repo refs name no blocker" -- openspec/specs/roadmap-refine/waits/spec.md` and post in the same comment on the item that it finds no line, so the living spec of the wait states the new rule.
