# Design

## Decisions

- `with_render` in `run.py` skips rows 9 and 11 for a leaf repository, on the path that skips them for the template repository (#7873).
- The match uses `GitHubClient.is_repository`, so a renamed leaf repository stays exempt. A read that fails makes the row `not readable`, and the row writes nothing.
- `unreported_checks` takes `leaf`. Row 10 then leaves out each baseline check that a rendered workflow reports, and keeps each check of the live ruleset and of `github/repository.yaml`.
- The list is empty by default, so the code names no repository.

## Rejected alternatives

- A default of `dan-petty/devtools`: #10498 requires that the exemption comes from configuration, not from a repository name in the code.
- Make `github.template_repository` a list: `run.read_baseline(template)` in `run.py` renders from that one repository, so it is the source and not an exemption.
- Skip row 10 for a leaf repository: the ruleset of row 10 also holds the `deletion` and `non_fast_forward` rules (`RULESET` in `tests/support/github_repository.py`).
- Drop each baseline check for a leaf repository: a check that no rendered workflow reports, such as `K8s` in the test ruleset, is no check of a template workflow.
- Take a repository with no `.copier-answers.yml` as a leaf: a new repository has none, and row 9 onboards it (`_derive_repo_answers` in `run.py`).
