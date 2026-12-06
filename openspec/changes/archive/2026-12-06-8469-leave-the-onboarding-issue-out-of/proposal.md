# Proposal: #8469

## Why

The `onboard` row of the Service opens one issue for each repository that misses an onboarding dependency, and the body of that issue starts with `<!-- devops roadmap onboard -->` (`src/devops_cli/github/onboard/service_onboard.py:139`). That issue is a status record and names no change that an agent can build, but intake takes it as a Candidate and refine spends a model round on it: the one open issue of the snapshot of this run whose body holds the marker, `#8469`, holds `priority/p1-high`, `status/ready`, `type/bug`, `scope/roadmap`, `value/medium` and `effort/low`, which intake and refine set, and a Conventional Commit title that the retitle step wrote. The listing already leaves out the Dependency Dashboard of Renovate (`roadmap.skip_authors`), and it leaves out no such issue by its body.

## What Changes

- `src/devops_cli/roadmap/stores/store.py` SHALL hold one predicate `is_onboarding_issue(issue)` that is true when the body of the issue starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, and false when the marker comes after other text.
- `roadmap_issues` SHALL leave out an issue whose `is_onboarding_issue` is true, beside the pull requests and the issues of `roadmap.skip_authors`. `select_items`, `select_candidates`, the intake listing, the retitle sweep, `store.items`, `store.backlog`, `store.open_items` and `devops roadmap inbox` read that one function, so they name no such issue.
- Intake SHALL compare no candidate with such an issue. The open issues come from `roadmap_issues`, and the issues closed as completed in the last 90 days come from `store.fixed_before` (`src/devops_cli/roadmap/intake/intake.py:1604`), which `roadmap_issues` does not cover, so `plan_intake` SHALL leave the onboarding issue out of that set too.
- `_find_onboarding_issue` (`src/devops_cli/roadmap/explain.py:283`) SHALL use `is_onboarding_issue`, so `devops roadmap explain` names the onboarding issue of the repository and names no issue that quotes the marker after other text.
- `docs/roadmap/intake.md` and `docs/roadmap/inbox.md` SHALL name `<!-- devops roadmap onboard -->` as an issue that no roadmap row takes.
- The change carries three deltas: `roadmap-item-labels` MODIFIES `An Item is an issue with a priority label` and ADDS `The onboarding issue of the Service is no work item`, `roadmap-intake-duplicates` MODIFIES `Fixed-before candidates`, and `roadmap-explain` MODIFIES `Explain names the open onboarding issue for missing dependencies`. Each requirement states a rule that this change makes wrong, and a `devops roadmap explain` message and a store listing are observable behavior.
- The change adds no command, no option and no setting, so it regenerates no page under `docs/commands/`.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-item-labels`: the Item and Candidate lists, and every selection of a roadmap row, leave out the issue whose body starts with the onboarding marker.
- `roadmap-intake-duplicates`: the fixed-before set of the duplicate search holds no onboarding issue.
- `roadmap-explain`: the explanation names the open onboarding issue by the same start-of-body test as the roadmap listing.

## Impact

- Code: `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/explain.py`.
- Tests: `tests/roadmap/stores/test_roadmap_store_onboarding_issue.py` (new), `tests/roadmap/intake/test_roadmap_intake_duplicates.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/docs/test_docs.py`.
- Documents: `docs/roadmap/intake.md`, `docs/roadmap/inbox.md`.
- No new dependency, no new setting and no new message. `pyproject.toml` gains no line. No internal code is deleted: the constant `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` exists (`src/devops_cli/config/constants.py:4405`), and the change adds one predicate and three filters.
- The item that this change delivers is the one open issue of the snapshot whose body starts with the marker, so the merged filter leaves `#8469` out of every roadmap listing, and `devops roadmap explain 8469` names it as no Item. The delivery closes that issue in the same merge, so no roadmap row has work left on it.
- The output of a command changes for an onboarding issue of another repository: `devops roadmap explain <number>` names it as no Item, and `devops roadmap inbox` lists no line for it.

## Feasibility

- The premise holds at `origin/main` (`241bf02cf`), on Python 3.14.10. A probe of this run built the in-memory store with three issues: two whose body starts with `<!-- devops roadmap onboard -->`, one of them with `priority/p2-medium` and `status/new`, and one whose body quotes the marker after other text. It printed `roadmap_issues: [1, 2, 3]`, `select_items: [1]` and `select_candidates: [2, 3]`, so the listing, the Item list and the Candidate list take the onboarding issue today.
- The second gap is real, and `roadmap_issues` does not cover it. A second probe seeded the onboarding issue closed as completed and one open candidate, and printed `fixed numbers: [1]` and `comparison entries: [(1, True)]` from `_comparison` (`src/devops_cli/roadmap/intake/intake.py:896`), so the duplicate search of intake compares a candidate with a closed onboarding issue today. `src/devops_cli/roadmap/intake/intake.py:1604` reads that set from `store.fixed_before`, which returns every issue that `is_fixed_since` matches and no listing filter.
- The third gap is real. A third probe seeded one open issue whose body holds the marker after other text, and `_find_onboarding_issue` returned its number, so the explanation names a quoting issue today.
- The marker has one home: `src/devops_cli/config/constants.py:4405` declares `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, `src/devops_cli/github/onboard/service_onboard.py:139` writes it as the first line of the body, and `src/devops_cli/roadmap/explain.py:29` imports it. The change adds no constant.
- The predicate has a precedent in the same module: `is_brain_tracker_issue` (`src/devops_cli/roadmap/stores/store.py:1463`) tests a marker of a body for the same purpose, is exported in `__all__` (`:1904`) and is imported by intake and by explain.
- The census of the set that the issue names, from the snapshot of this run: `issue-index.jsonl` holds 324 open issues of devops-cli, and exactly 1 of them holds `<!-- devops roadmap onboard -->`, at the start of its body (`#8469`). 0 of them hold the marker after other text, so the "quoted marker" case of the delta has no member in this repository today. The issue names 9 repositories, and the snapshot holds devops-cli only, so the count of the other 8 is unverified here; the command that gives it for one repository is `uv run devops gh issue list --repo <owner>/<name> --state open --json number,body`, and the first group of the tasks runs it. Each member is decided as removed from the roadmap listing, with no restriction and no allowlist.
- The capability limits hold: `grep -c "^### Requirement:" openspec/specs/roadmap-item-labels/spec.md` gives 27, `openspec/specs/roadmap-explain/spec.md` 18 and `openspec/specs/roadmap-intake-duplicates/spec.md` 17, so the one requirement that the change adds takes `roadmap-item-labels` to 28 of its limit of 80.
- A first check against the real system: `uv run pytest -n 4 tests/roadmap/stores/test_roadmap_store_onboarding_issue.py tests/roadmap/intake/test_roadmap_intake_duplicates.py tests/roadmap/test_roadmap_explain.py tests/docs/test_docs.py` on the branch, then `uv run devops docs check`, then `npm exec --offline -- openspec validate --all --strict`.

## Existing Tool Considered

The alternatives check of 2026-12-04 records the verdict `none` and names no tool: three searches for issue-triage and backlog tools found only generic triage documentation, and no open tool filters a project's own roadmap listing by a body marker. The setting `roadmap.skip_authors` cannot carry the need, because it matches an author login (`src/devops_cli/roadmap/stores/store.py:1451`) and the App `devops-cli-service` also files real work items: `store.create_issue` at `src/devops_cli/roadmap/intake/intake.py:1723` files each new candidate as the caller, and the Service is that caller. The change builds one predicate and three filters: about 20 lines of Python and 4 tests, about 20,000 tokens and about 1 hour to build. The cost to keep is near zero, because the predicate has no dependency and no version to update. The change deletes no internal code.

## Dependencies

None.
