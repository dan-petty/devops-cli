# Design

## Context

See `proposal.md` - Why for the defect. The current state that shapes the approach:

- One rule serves stage, implement and refine: `open_blockers` and `open_dependency` (`src/devops_cli/roadmap/dependencies.py:54`, `:130`). Both take numbers of this repository and a `found` callable over the open listing, so a blocker is open when the listing holds it. `open_dependency` also builds `DependencyGraph`, whose edges are `int` numbers (`src/devops_cli/roadmap/refine/refine.py:1744`).
- The two producers of a blocker are `body_dependencies` (`src/devops_cli/roadmap/refine/refine.py:1527`), which reads the Dependencies section, and `recorded_blockers` (`:3112`), which reads the job record `refine.blocked_by`. Both return `list[int]`.
- #8448 already built the cross-repository read for a wait on a person, and this change reuses its parts: `_parse_issue_ref` (`src/devops_cli/roadmap/refine/refine.py:3331`) turns a reference into `(repository, number)`, `_allowed_wait_repos` (`:3216`) gives the configured spelling of each `service.repos` repository in a case-folded map, and `_named_cause_ended` (`:3352`) reads an issue of another repository with `get_roadmap_store(repo).item(number)` through a `repo_stores` cache.
- The record keys are text joined by a comma: `refine.wait_refs` holds `#12` and `owner/name#12` already (`:3432`), and `refine.blocked_by` holds numbers (`:6360`). `devops roadmap explain` and `devops roadmap inbox` print the record text, so a reader that keeps the text needs no change.
- A stage Job and an implement Job read their settings from the ConfigMap `devops-cli-config` and `devops-cli-config-overrides` mounted at `/config` (`k8s/devops/cronjob-stage.yaml:99-103`, `:321-324`; `k8s/devops/cronjob-runner.yaml:67-69`, `:349`), so `service.repos` is in the pod of each job. `ServiceConfig.repos` is `src/devops_cli/config/settings.py:1748`.
- The store reads the blockers of an issue from GitHub already: `blocked_by_endpoint` (`src/devops_cli/roadmap/stores/github_store.py:817`) and `_BlockerPayload`, which holds `number` and `repository_url` (`:316-321`). `blocked_by` keeps only the blocker whose `repository_url` is absent or ends with `/repos/{self._repo}` (`:1420`).

## Goals / Non-Goals

**Goals:**

- One reference form for a blocker, from the parser to the store to the record, so no module invents a second form.
- One read of the state of a blocker of another repository for each selection, so a round of stage, implement or refine sends one request for each blocker and no more.
- The behavior of this repository unchanged, including the 7 cases of `tests/roadmap/refine/test_roadmap_refine_dependencies.py`, which compare `body_dependencies` with a list of numbers (`:45-54`).

**Non-Goals:**

- The reply schema and the prompt of the refine model (`RefinementProposal.dependencies` stays `list[int]`, `src/devops_cli/ai/tasks/roadmap_refine_proposal.md` stays as it is). The item's body is the source of a cross-repository reference, so no model reply has to change and no reply of today fails.
- The `Dependencies:` line of the plan of a change folder, which implement reads through `issue_dependencies` (`src/devops_cli/roadmap/implement/implement.py:468`). It names the issues of this repository by number, and the issue body names only the section of the item.
- The rule of the wait on a person, which #8448 built. This change only drops the sentence that the new rule makes false.
- A cycle across two repositories, and the transfer of a blocker issue into the repository of the item.

## Decisions

- **A blocker reference is `int | str`: the number of an issue of this repository, or the text `owner/name#<n>`.** `refine.py` declares `BlockerRef = int | str` and three helpers beside `_parse_issue_ref`: `ref_text(ref)` gives `#12` or `dan-petty/infra#7`, `refs_text(refs)` joins them with `, `, and `own_blockers(refs)` keeps the numbers. `body_dependencies` and `recorded_blockers` return `list[BlockerRef]`; `open_blockers` returns `tuple[BlockerRef, ...]`. A list of numbers for the own repository is what the current tests compare against, so a reference of this repository stays a number and those tests keep their form.
- **The `service.repos` rule is applied by the two producers, and again by the cache.** `body_dependencies(body, *, service_repos=None)` and `recorded_blockers(item, *, service_repos=None)` keep a qualified reference only when `_allowed_wait_repos(service_repos)` names its repository, and give the configured spelling. `BlockerReads` holds the same map and answers `False` with no request for a repository that the map does not name, so a caller that forgets the filter still sends no request.
- **One `BlockerReads` per selection holds the state.** The class is a dataclass in `dependencies.py`: `_stores: dict[str, RoadmapStore]` from `get_roadmap_store` and `_open: dict[tuple[str, int], bool]` keyed by the case-folded repository and the number, so the first read of a blocker answers each later one in the selection. The stage `_Judge` and the implement `_Judge` hold it in a `cached_property` beside `_graph`; refine holds it on `_Selection` beside `_repo_stores` (`src/devops_cli/roadmap/refine/refine.py:4118`), and `_still_waiting` hands the same one to `_blocked_wait_details` and to `_named_cause_ended`.
- **`open_blockers` splits the references and keeps the own path as it is.** An `int` goes through `found` and `tree` as today, so the tracker, the parent and the cycle rules do not change; a `str` goes through `reads.is_open(ref)` and gives the reason when the issue is open. `open_issue_dependencies(item, refs, open_numbers, items, *, reads=None)` passes `reads` down and names each blocker of the reason through `refs_text` (`src/devops_cli/roadmap/dependencies.py:121`), and `open_dependency` gains `reads` beside its `graph` keyword (`:130`). With `reads` absent a qualified reference gives no blocker and sends no request, which is what `DependencyGraph.of` and `_tracker_entry` need. `_tracker_entry` (`:160`) keeps the numbers of this repository, because a `TrackerEntry` describes the board of one repository (`:43`).
- **The dependency graph keeps own edges.** `_edges_of` (`:1774`) and `DependencyGraph.with_edges` (`:1769`) keep the numbers of a reference list, so the graph that `refine.py:5904` extends stays a graph of this repository and `DependencyGraph.of` still sends no request.
- **The store keeps the blocker as `owner/name#<n>`, with the repository from the two path segments after `/repos/` of `repository_url`.** `blocked_by(number, *, service_repos=None)` reads `_allowed_wait_repos(service_repos)` and returns the configured spelling, so `dan-petty/Infra` and `dan-petty/infra` give one form. The path segments, and not `urlsplit(...).hostname`, keep a GitHub Enterprise host working, which is the reason the current code compares a path suffix (`github_store.py:1420`). A blocker whose `repository_url` is absent stays the number of this repository, as today.
- **The own-board readers narrow the new form and keep their behavior.** `src/devops_cli/roadmap/steps/inherit.py:155`, `steps/premise.py:291`, `resolve.py:410` and `consolidate_shortlist.py:205` wrap their `store.blocked_by(...)` result with `own_blockers(...)`, and `consolidate_shortlist.py:174` does the same for `body_dependencies`. Each reads the board of this repository, which holds no node for another repository, so a cross-repository blocker is not its business.
- **Refine carries a cross-repository reference of the body into its own section and its record.** The round reads `body_dependencies(item.body, service_repos=...)` once, keeps the `str` references, and hands them to `_open_dependencies` and to `render_proposal_section(..., repository_dependencies=...)`, which writes them after the numbers of the proposal. So the section that refine renders names the blocker, the next round reads it from the body again, and `refine.blocked_by` holds it. The reply model keeps `dependencies: list[int]`, so no reply of today fails and the prompt needs no sentence that the request cannot support (the request names no `service.repos`).
- **`refine.blocked_by` holds `owner/name#<n>` and a bare number for this repository.** `next_step_of` and `RefinedItem.blocked_by` take `tuple[BlockerRef, ...]`, and the record write joins `ref_text` of each. A reader that holds the text, such as `inbox.py:215`, needs no change.

## The reference form

```python
BlockerRef = int | str
"""A blocker: the number of an issue of this repository, or the text `owner/name#<n>` of an
issue of another `service.repos` repository (#6519)."""


def ref_text(ref: BlockerRef) -> str:
    """`#12` for a number, and the text itself for a reference of another repository."""
    return f"#{ref}" if isinstance(ref, int) else ref


def refs_text(refs: Iterable[BlockerRef]) -> str:
    """The references in the form of a message: `#2, dan-petty/infra#7`."""
    return ", ".join(ref_text(ref) for ref in refs)
```

## The read of another repository

```python
@dataclass
class BlockerReads:
    """The state of each blocker of another `service.repos` repository that one selection read
    (#6519). The first read of a blocker answers each later one, so a round reads it one time."""

    service_repos: Collection[str] | None = None
    _allowed: dict[str, str] | None = None
    _stores: dict[str, RoadmapStore] = field(default_factory=dict[str, RoadmapStore])
    _open: dict[tuple[str, int], bool] = field(default_factory=dict[tuple[str, int], bool])

    def is_open(self, ref: str) -> bool:
        """Whether `ref` names an open issue of a `service.repos` repository. A reference to
        another repository, or to a repository outside `service.repos`, is no blocker."""
        ...
```

## Rejected alternatives

- **`body_dependencies` returns `list[str]` only, with `#12` for this repository.** The current tests compare it with a list of numbers (`tests/roadmap/refine/test_roadmap_refine_dependencies.py:53`: `== ([], [], [4989, 5134], [2, 4])`), so that form rewrites the 7 own-repository cases of that file and their readers for no gain.
- **A frozen dataclass `IssueRef(repo, number)` for a blocker.** Same breakage of the own-repository tests, and `refine.wait_refs` already holds the text form (`src/devops_cli/roadmap/refine/refine.py:3432`), so the change would add a second form of the same thing.
- **A separate `body_blocker_refs` beside `body_dependencies`.** The requirement of the delta names the reader of the Dependencies section as the one that returns the reference, and a second function would leave the first one returning a form that the jobs must not read.
- **`RoadmapStore.blocked_by` keeps `list[int]` and a new method gives the references.** Every caller of `blocked_by` reads the blockers of an issue, and a second method would let one of them read the incomplete list; the requirement of the delta names `blocked_by`.
- **`open_blockers` reads another repository itself, with no cache.** `open_dependency` is called for each item of a listing and each call builds no store today, so a read for each call is a request for each item that names the same blocker. The `BlockerReads` cache is the reason that the requirement of the delta holds.
- **A direct REST call in `dependencies.py`.** It bypasses the store, its authentication and its listing cache, and it would be a second path to the endpoint that `blocked_by_endpoint` already builds (`src/devops_cli/roadmap/stores/github_store.py:817`).
- **The refine reply gains a field for a cross-repository dependency.** The request names no `service.repos` (`_proposal_request`, `src/devops_cli/roadmap/refine/refine.py:4672`), so a model could not tell a managed repository from another one, and the prompt would describe a rule that the request does not carry. The body already names the reference, and refine reads it.
- **`DependencyGraph` keeps a cross-repository edge as text.** The graph is a graph of the items of one listing (`src/devops_cli/roadmap/refine/refine.py:1728`), so a node of another repository has no state, no tracker and no cycle, and `DependencyGraph.of` would send a request that its docstring forbids.
- **A cross-repository blocker becomes a person wait, as in the suspected block of #8448.** The issue rejects that: the Dependencies section and the GitHub issue dependency would still hold nothing back, and a person would keep the order by hand.

## Risks / Trade-offs

- A blocker of another repository costs one listing of that repository's store, so a round that holds many cross-repository blockers opens many stores. `BlockerReads` keeps one store for each repository and one answer for each issue, which bounds the cost to one read for each blocker of a selection.
- A `service.repos` repository that the GitHub App installation does not cover fails the read with the error of the store, and the round stops. The Service opens a store for each repository of `service.repos` (`src/devops_cli/server/service.py:1472`), so the App already covers them, and the error names the repository.
- `blocked_by` reads the settings, so a unit test that does not set `service.repos` gets the empty default and the drop of today. Each test of the new rule sets `DEVOPS_CLI_SERVICE_REPOS`, as `tests/roadmap/refine/test_roadmap_refine_person_wait.py:754` does.
- The dependency graph gives no edge for a cross-repository blocker, so a cycle that closes through another repository is not detected. The graph holds no node for another repository, and the requirement of the delta keeps a cycle a cycle of this repository.
- A record written before this change holds no reference of another repository, because the old store dropped it, so no record needs a migration and no reader sees a mixed form of the old kind.
- A refine round reads the body once more for the cross-repository references, beside the read that `_open_dependencies` already does of the proposal. The round reads one body of one item, so the cost is one parse.

## Migration Plan

- No data migration. `refine.blocked_by` gains the new form only when a round writes it, and the old form stays readable.
- No manifest, no setting and no dependency. The Service and the runner Jobs read the same ConfigMap, so the change takes effect with the release of the image.
- Rollback is the revert of the commit. A record that holds `owner/name#<n>` then gives no blocker, because the old `recorded_blockers` keeps only the decimal parts (`src/devops_cli/roadmap/refine/refine.py:3114`), and the item moves on as it does today.

## Open Questions

- Whether the `Dependencies:` line of the plan of a change folder should also read a reference of another repository (`src/devops_cli/roadmap/implement/implement.py:468`). Deferrable: the issue names the Dependencies section of the item, no plan test names another repository, and a plan that does would still hold the item through the section of the body.
