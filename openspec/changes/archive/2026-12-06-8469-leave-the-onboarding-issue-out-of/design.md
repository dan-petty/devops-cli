# Design

## Context

See `proposal.md` - Why for the problem. Three readers take the roadmap listing, and each needs the same test of an issue body:

- `roadmap_issues` (`src/devops_cli/roadmap/stores/store.py:1445`) is the one gate of every listing: `select_items` (`:1457`), `select_candidates` (`:1471`), the intake run (`src/devops_cli/roadmap/intake/intake.py:1606`), the retitle sweep (`src/devops_cli/roadmap/steps/retitle.py:303`) and the store's `items`, `backlog` and `open_items` (`src/devops_cli/roadmap/stores/github_store.py:1177`) call it.
- `store.fixed_before` (`src/devops_cli/roadmap/stores/github_store.py:1482`) answers the issues closed as completed and the pull requests merged since a time, and `roadmap_issues` does not reach it. Intake reads it for the duplicate search (`src/devops_cli/roadmap/intake/intake.py:1604`).
- `_find_onboarding_issue` (`src/devops_cli/roadmap/explain.py:283`) reads `store.issues()` directly, because the explanation must name an issue that no listing holds.

`CONST_ROADMAP_ONBOARD_ISSUE_MARKER` (`src/devops_cli/config/constants.py:4405`) holds the text `<!-- devops roadmap onboard -->`, and the `onboard` row writes it as the first line of the body (`src/devops_cli/github/onboard/service_onboard.py:139`).

## Goals / Non-Goals

**Goals:**

- One test of "this issue is the onboarding issue of the Service", read by every listing and by the explanation.
- The listing leaves the onboarding issue out, and an issue that quotes the marker after other text stays a work item.

**Non-Goals:**

- A label on the onboarding issue. It holds none today, and a label needs a writer, a backfill and a filter that no row reads.
- A change of `_find_open_onboarding_issue` (`src/devops_cli/github/onboard/service_onboard.py:162`), which still finds the open issue whose body holds the marker anywhere. It writes the issue and reads no listing, and no acceptance criterion of #8469 names it.
- A setting. The marker is a constant of the protocol between the `onboard` row and the roadmap listing, not a value of a deployment.

## Decisions

- **One predicate in the store, `is_onboarding_issue(issue)`.** It returns `issue.body.lstrip().startswith(CONST_ROADMAP_ONBOARD_ISSUE_MARKER)`. It sits beside `is_brain_tracker_issue` (`src/devops_cli/roadmap/stores/store.py:1463`), which tests a marker of a body for the same purpose, and the module exports it in `__all__` (`:1904`). `explain.py` imports it from `devops_cli.roadmap.stores.store`, which it already imports (`src/devops_cli/roadmap/explain.py:54`), so the import of `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` at `:30` goes.
- **The start of the body, after the leading whitespace, is the test.** The `onboard` row writes the marker as the first line (`src/devops_cli/github/onboard/service_onboard.py:139`), so a body that starts with it is the status record, and a body that holds it after other text is a work item that quotes it. `lstrip()` covers the leading blank line or spaces that a person or a job leaves above the marker.
- **The filter sits in `roadmap_issues`, not in each row.** One list holds the rule, and the rows that read a listing cannot diverge from it. `select_items` and `select_candidates` keep their bodies.
- **Intake filters the fixed-before set at the point it builds the run.** `plan_intake` reads `store.fixed_before` and passes it to `_Run` (`src/devops_cli/roadmap/intake/intake.py:1604`), and `_comparison` (`:896`) is its one reader. `fixed_before` is a store read of every closed issue, so a filter inside it would change a store contract that names no listing, and a filter in `_comparison` would leave the number in `_Run.fixed`. The filter goes where the run is built, so `_Run.fixed` holds no onboarding issue for any reader.
- **The explanation keeps its own finder and shares the test.** `_find_onboarding_issue` reads `store.issues()`, which holds the onboarding issue after the listing filter, so the explanation can still name it. It asks `is_onboarding_issue` instead of testing the marker itself.

## Rejected alternatives

- **`CONST_ROADMAP_ONBOARD_ISSUE_MARKER in issue.body` as the test.** A probe of this run seeded the one open issue whose body holds the marker after other text, and `_find_onboarding_issue` returned its number, so the explanation names a quoting issue. The snapshot holds 0 of 324 open issues whose body quotes the exact marker, but it holds `#3753`, whose body cites `devops roadmap onboard` in a premise line, so an issue body does cite the row. A body-wide test hides an item that quotes the marker, and the explanation names the wrong issue.
- **A filter in `store.fixed_before`.** It is a store read of every closed issue (`src/devops_cli/roadmap/stores/github_store.py:1482`) whose docstring names no listing and no row, and its one caller is intake (`src/devops_cli/roadmap/intake/intake.py:1604`). A filter there hides a closed onboarding issue from a later caller that needs it, such as a review of the onboarding of a repository.
- **A new label `source/onboard` on the issue that the row creates.** The row writes `labels: []` (`src/devops_cli/github/onboard/service_onboard.py:285`), so the change adds a writer, a backfill for the open onboarding issue of each of the 9 repositories that #8469 names, and a filter that reads a label rather than the marker that the row already writes. The marker is in the body of every such issue today, and no backfill is needed for it.
- **The App login in `roadmap.skip_authors`.** The setting matches the author login (`src/devops_cli/roadmap/stores/store.py:1451`), and the Service files real work items: `store.create_issue` at `src/devops_cli/roadmap/intake/intake.py:1723` files each new candidate as its caller. The rule would hide those items.

## Risks / Trade-offs

- [The item that this change delivers holds the marker as the first line of its body, so the merged filter hides it] → The delivery closes `#8469` in the same merge, so no round has work left on it. The filter reaches `main` only with that merge, so no round needs the item after it.
- [An issue that a person pastes an onboarding report into leaves the roadmap] → That body is the status record, and a person who wants an item writes its own text. The docs name the marker, so a person sees the rule.
- [A row that reads `store.issues()` directly keeps the onboarding issue] → Only `_find_onboarding_issue` does, and it must: the explanation names the issue that the listing hides. The test of the explanation holds both cases.

## Open Questions

None.
