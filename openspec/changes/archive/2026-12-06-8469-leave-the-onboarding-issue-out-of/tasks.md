# Tasks: #8469

## 1. The census of the issues that the change serves

Kind: other. Reads: the snapshot of the plan run, `src/devops_cli/config/constants.py`, `src/devops_cli/github/onboard/service_onboard.py`. Changes: none.

- [x] 1.1 Confirm that the census stays a step of the Service, and record why it does not run in the delivery: the delivery environment holds no GitHub credential, so `uv run devops gh issue list --repo dan-petty/devops-cli --state open` prints `GitHub is not authenticated`, and `gh auth token` printed no token. The command of the Workflow follow-up names each open issue of each repository of `service.repos` whose body starts with `<!-- devops roadmap onboard -->`, with the decision `removed` for each. The snapshot of the plan run holds 1 such issue of the 324 open issues of devops-cli (`#8469`), and 0 issues whose body holds the marker after other text.
  - Verification: `$ uv run devops gh issue list --repo dan-petty/devops-cli --state open --json number,body --limit 500`

## 2. The roadmap listing leaves the onboarding issue out

Kind: behavior. Reads: `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/stores/test_roadmap_store_tool_issues.py`, `tests/support/fakes/roadmap_store.py`. Changes: `src/devops_cli/roadmap/stores/store.py`, `tests/roadmap/stores/test_roadmap_store_onboarding_issue.py`.

- [x] 2.1 Write `tests/roadmap/stores/test_roadmap_store_onboarding_issue.py` in the form of `tests/roadmap/stores/test_roadmap_store_tool_issues.py`, with the marker imported as `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` and the store of `tests/support/roadmap_intake.py` (`Roadmap().store`): `test_the_listing_leaves_out_the_onboarding_issue` seeds one issue with the body `CONST_ROADMAP_ONBOARD_ISSUE_MARKER + "\n\nThis repository is missing one or more onboarding dependencies checked by the Service.\n"` and `fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"}`, and a second issue with the body `"The body."`, and asserts that `roadmap_issues(store.issues())` names the second issue only; `test_leading_whitespace_before_the_marker_hides_the_issue` seeds one issue with the body `"\n  " + CONST_ROADMAP_ONBOARD_ISSUE_MARKER + "\n"` and a second issue with the body `"The body."`, and asserts the same; `test_the_item_and_candidate_lists_hold_no_onboarding_issue` seeds one marker-first issue with `{ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"}` and one marker-first issue with no priority, and asserts that `select_items` and `select_candidates` are both empty; `test_a_body_that_quotes_the_marker_stays_a_listing_entry` seeds one issue with the body `"The body.\n\n" + CONST_ROADMAP_ONBOARD_ISSUE_MARKER + "\n"` and `priority/p2-medium`, and a second issue whose body starts with the marker, and asserts that `roadmap_issues` and `select_items` name the quoting issue only
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_roadmap_store_onboarding_issue.py` fails on the base
- [x] 2.2 Add `is_onboarding_issue(issue: IssueRecord | Item) -> bool` beside `is_brain_tracker_issue` in `src/devops_cli/roadmap/stores/store.py`, which returns `issue.body.lstrip().startswith(CONST_ROADMAP_ONBOARD_ISSUE_MARKER)` and names the `onboard` row as its writer; import the constant from `devops_cli.config.constants`, add the name to `__all__` in its order, leave such an issue out of the list of `roadmap_issues`, and name the rule in the docstring of `roadmap_issues` and in the paragraph of the module docstring that names `roadmap.skip_authors`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_roadmap_store_onboarding_issue.py tests/roadmap/stores/test_roadmap_store_tool_issues.py tests/roadmap/stores/test_roadmap_store_contract.py`

## 3. Intake compares no candidate with the onboarding issue

Kind: behavior. Reads: `src/devops_cli/roadmap/intake/intake.py`, `tests/roadmap/intake/test_roadmap_intake_duplicates.py`, `tests/support/roadmap_intake.py`. Changes: `src/devops_cli/roadmap/intake/intake.py`, `tests/roadmap/intake/test_roadmap_intake_duplicates.py`.

- [x] 3.1 Add two cases to `tests/roadmap/intake/test_roadmap_intake_duplicates.py`: `test_intake_compares_no_candidate_with_the_onboarding_issue` seeds an open issue titled `Cache embeddings` whose body starts with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, seeds the candidate `Keep embeddings cached`, runs `roadmap.run(FakeModel(duplicates={"Keep embeddings cached": "Cache embeddings"}))`, and asserts that the shortlist of the request holds no number of the onboarding issue and that the decision of the candidate holds `possible_duplicate` `None`; `test_a_closed_onboarding_issue_is_no_fixed_before_original` seeds the same two issues with `state=GitHubState.CLOSED` and `state_reason="completed"` on the onboarding issue, runs the same way, and asserts the same two facts
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_duplicates.py` fails on the base
- [x] 3.2 Leave the onboarding issue out of the `fixed` set that `plan_intake` reads at `src/devops_cli/roadmap/intake/intake.py:1604`, with `is_onboarding_issue` imported from `devops_cli.roadmap.stores.store`, and extend the docstring of `plan_intake` to say that intake compares no candidate with the onboarding issue, open or closed
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake`

## 4. The explanation applies the same start-of-body test

Kind: behavior. Reads: `src/devops_cli/roadmap/explain.py`, `tests/roadmap/test_roadmap_explain.py`. Changes: `src/devops_cli/roadmap/explain.py`, `tests/roadmap/test_roadmap_explain.py`.

- [x] 4.1 Add `test_explain_names_no_onboarding_issue_that_quotes_the_marker` beside `test_explain_names_open_onboarding_issue_when_openspec_is_missing` in `tests/roadmap/test_roadmap_explain.py`: untrack `openspec/config.yaml` of `job_world.repo`, seed the item with `_seed`, create one issue whose body is `"The body.\n\n" + CONST_ROADMAP_ONBOARD_ISSUE_MARKER + "\n"`, and assert that `_explain(job_world, number).onboarding_issue` is `None` and that `render_explanation` names no number of that issue
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py` fails on the base
- [x] 4.2 Make `_find_onboarding_issue` (`src/devops_cli/roadmap/explain.py:283`) ask `is_onboarding_issue` of each open issue of the store, import it from `devops_cli.roadmap.stores.store`, and drop the import of `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` at `src/devops_cli/roadmap/explain.py:30`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py`

## 5. The documents name the marker

Kind: documents. Reads: `docs/roadmap/intake.md`, `docs/roadmap/inbox.md`, `tests/docs/test_docs.py`. Changes: `docs/roadmap/intake.md`, `docs/roadmap/inbox.md`, `tests/docs/test_docs.py`. The test of task 5.2 is no test of new behavior: it is the check that the sentence stays in the two documents, which the acceptance criteria of #8469 asks for.

- [x] 5.1 Add one sentence to the paragraph at `docs/roadmap/intake.md:12` that names `<!-- devops roadmap onboard -->` as the first line of the body of the onboarding issue of the Service, a status record that no roadmap row takes and that intake compares no candidate with (#8469); add one sentence to the paragraph under `docs/roadmap/inbox.md:9` that the same issue is no Item and no Candidate, so the inbox lists no line for it (#8469)
  - Verification: `$ uv run devops docs check`
- [x] 5.2 Add `test_roadmap_pages_name_the_onboarding_marker_as_no_row_item` beside `test_intake_doc_shadow_mode_names_jev_passthrough` in `tests/docs/test_docs.py`, which reads `docs/roadmap/intake.md` and `docs/roadmap/inbox.md` under `REPO_ROOT` and asserts that each holds the text `<!-- devops roadmap onboard -->`
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py`

## Criteria

- Group 1: The Workflow follow-up names the census of each open issue of each repository of `service.repos` whose body starts with `<!-- devops roadmap onboard -->`, with the decision `removed` for each, and it names the repository of each.
- Group 2: `roadmap_issues` holds no issue whose body starts with the marker after the leading whitespace, and holds an issue whose body holds the marker after other text.
- Group 2: `select_items` and `select_candidates` hold no onboarding issue, also when it holds `priority/p2-medium` and `status/new`.
- Group 2: `is_onboarding_issue` is exported in `__all__`, and the docstring of `roadmap_issues` names the rule.
- Group 3: Intake compares no candidate with an open onboarding issue and with one closed as completed in the last 90 days: the shortlist holds neither, and the candidate holds no possible original and no flag from it.
- Group 3: The duplicate search keeps every other item and every other issue closed as completed or merged in the last 90 days, which the cases of `tests/roadmap/intake/test_roadmap_intake_duplicates.py` and `tests/roadmap/intake/test_roadmap_intake_fixed_before.py` still prove.
- Group 4: `devops roadmap explain` names the open onboarding issue whose body starts with the marker, and names no issue that holds the marker after other text.
- Group 5: `docs/roadmap/intake.md` and `docs/roadmap/inbox.md` each hold `<!-- devops roadmap onboard -->`, and `tests/docs/test_docs.py` passes.
- Group 5: The three deltas state the rules of groups 2, 3 and 4, and `npm exec --offline -- openspec validate --all --strict` exits 0.

## Workflow follow-up

- The finder `_find_open_onboarding_issue` (`src/devops_cli/github/onboard/service_onboard.py:162`) still matches the marker anywhere in a body, so a person's issue that quotes the marker can be taken for the onboarding issue of its repository and have its body rewritten by the `onboard` row. This change does not touch it: no acceptance criterion of #8469 names it, and it is the writer of the issue, no reader of the listing. It needs a follow-up issue that gives it the start-of-body test of `is_onboarding_issue`, which this plan does not file.
- Pending an agent: after the release that carries the merge reaches the cluster, read the comments of the next onboarding issue that the Service opens with `uv run devops gh issue view <number> --repo <owner>/<name> --json comments`; the review agent posts one comment on this item that holds no comment whose body starts with `<!-- devops roadmap intake: reason -->` and none whose body starts with `<!-- devops roadmap refine: next step -->`. No test proves this check: it reads a live repository after a release.
- Pending an agent: run `uv run devops gh issue list --repo <owner>/<name> --state open --json number,body --limit 500` for each repository of `service.repos`, and post in one comment the number of each open issue whose body starts with `<!-- devops roadmap onboard -->`; the plan run holds 1 for devops-cli (`#8469`) and no count for the other 8 repositories that #8469 names.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
