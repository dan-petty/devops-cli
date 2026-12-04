# Tasks

## 1. Test the cue of the sentence that names the issue

Kind: behavior. Reads: `src/devops_cli/docs/stale_issue.py`, `tests/docs/test_docs_stale_issue.py`. Changes: `src/devops_cli/docs/stale_issue.py`, `tests/docs/test_docs_stale_issue.py`.

- [ ] 1.1 Write the failing cases in `tests/docs/test_docs_stale_issue.py`, each one calling `check_stale_issue_cues`: `test_cue_in_another_sentence_gives_no_finding` gives no finding for the line `The plan landed (#2162). The row waits until a person stops it.`, `test_cue_in_the_issue_sentence_gives_a_finding` gives one finding for the line `The row waits until a person stops it (#2162).`, and `test_the_finding_names_the_issue_and_the_cue` reads `#2162 with "until"` for line 1 of `docs/TESTING.md`. Update each case that asserts the old text: `test_change_folder_and_pending_cue_fails`, `test_archived_change_folder_counts`, `test_generated_document_and_adr_in_force_are_scanned`, `test_cue_list_reports_the_census_lines_and_no_prose` and `test_check_docs_reports_the_stale_issue_cue`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` fails on the base
- [ ] 1.2 Split each line at the end of a sentence in `src/devops_cli/docs/stale_issue.py`, test each cue of `STALE_ISSUE_PENDING_CUES` against the sentence that names the issue, and give `#<issue> with "<cue>"` for each finding. Correct the docstring of the module and of `check_stale_issue_cues`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` passes

## 2. State the sentence rule in the contributing guide

Kind: other. Reads: `CONTRIBUTING.md`. Changes: `CONTRIBUTING.md`.

- [ ] 2.1 Rewrite the bullet "Drop the Pending Cue of a Delivered Issue" of `CONTRIBUTING.md`: a pending cue is a phrase in the sentence that names the issue, and a finding holds the path, the line, the issue number and the cue
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A test in `tests/docs/` gives a line with two sentences: one names the delivered issue and holds no cue, and the other holds `until` and names no issue. The check gives no finding.
- Group 1: The same test file shows that a sentence that names the delivered issue and holds `until` still gives a finding.
- Group 1: The finding text holds the issue number and the cue.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
