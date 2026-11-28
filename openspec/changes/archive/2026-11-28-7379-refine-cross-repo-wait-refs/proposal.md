# Proposal: #7379

## Why
`_text_issues` in `src/devops_cli/roadmap/refine/refine.py:2751` delegates to `issue_references(text)`, which reads every bare `#<n>` as an issue of the item's own repository. When a wait text names a cross-repository pull request such as `PR #5240` alongside `https://github.com/ansible/ansible-lint/pull/5240` (as in `dan-petty/homelab#61`), refine records `refine.wait_refs = #5240`, checks the wrong repository every round, and cannot track qualified own-repo `owner/name#<n>` references.

## What Changes
- Extend `_text_issues` and `_wait_refs` in `src/devops_cli/roadmap/refine/refine.py` to accept `repo: str | None = None`.
- Exclude bare `#<n>` numbers that match a GitHub `pull/<n>`, `issues/<n>`, or `discussions/<n>` URL of another repository in the same text.
- Parse qualified `owner/name#<n>` references and retain them iff `owner/name` matches the item's repository (case-insensitively).
- Pass `repo` from `_Selection` / `_still_waiting` / `_wait_state` (falling back to parsing `<owner>/<name>` from `item.url`).

## Capabilities

### Modified Capabilities
- `roadmap-refine/waits`: Ignore cross-repository link numbers and cross-repository qualified references in person wait texts while keeping qualified references of the item's own repository.

## Impact
- `src/devops_cli/roadmap/refine/refine.py`
- `tests/roadmap/refine/test_roadmap_refine_person_wait.py`
- `openspec/specs/roadmap-refine/waits/spec.md`

## Feasibility
Verified against `src/devops_cli/roadmap/refine/refine.py` (`_text_issues`, `_wait_refs`, `_wait_state`, `_still_waiting`, `_Selection`) and `tests/roadmap/refine/test_roadmap_refine_person_wait.py`.

## Existing Tool Considered
The alternatives check on `#7379` recorded `partly` for `semantic-release/issue-parser` (JavaScript package, no Python equivalent on PyPI, lacks the cross-repository link exclusion rule), so extending `_text_issues` directly (~25 lines) avoids a cross-runtime dependency.
