# Proposal: #7310

## Why
Row 9 (`template_row`) of `devops repos onboard` previously passed the open template branch head as `base_tree` to `POST /repos/{repo}/git/trees` with only missing baseline entries. Any file written by an older baseline that the new baseline dropped remained on `ci/repository-template`, and a default-branch file modified on the branch kept stale text. Also, the `branch-name` pre-commit hook refused commits on `ci/repository-template` (#7310).

## What Changes
- Compare the trees of the default branch head and open template branch head (`GET /repos/{repo}/git/trees/{sha}?recursive=1`), reporting `remove <path>` for template-only paths absent from both the default branch and the new baseline, and `restore <path>` for non-baseline paths differing from the default branch.
- Build the template branch tree on top of the default branch's head `tree.sha` (`base_tree`) with all missing baseline entries, reconciling an open PR even when the default branch already holds every baseline file.
- Accept `ci/repository-template` in the `branch-name` pre-commit hook (`--pattern`, `name`, comment) and document it in `CONTRIBUTING.md`.
- Update `READS` in `routes.py` and add recursive tree lookup support in `tests/support/github_repository.py`.

## Capabilities
- `repos-onboard`: reconcile dropped baseline files and default-branch drift on the open template pull request.
- `branch-name-hook`: allow exact branch name `ci/repository-template` alongside `<type>/<issue>-<slug>` and `copilot/<slug>`.

## Impact
- `src/devops_cli/github/onboard/template_pr.py`, `routes.py`
- `.pre-commit-config.yaml`, `CONTRIBUTING.md`
- `tests/github/onboard/test_onboard_rows.py`, `tests/support/github_repository.py`, `tests/git/test_branch_form.py`

## Feasibility
Confirmed against `src/devops_cli/github/onboard/template_pr.py`, `.pre-commit-config.yaml`, and issue #7310 reproduction.

## Existing Tool Considered
Copier (`https://github.com/copier-org/copier`, MIT, maintained) is already used to render baseline files, while row 9 keeps its existing thin adapter over the GitHub Git data API to manage the template pull request branch without cloning.
