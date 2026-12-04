# Design

## Decisions

- **Drop the scope of the delivery title in `_title` when the target repository declares no label for it**: the title check reads the `scopes` answer of the template, and that answer also gives the `scope/*` labels of `.github/labels.yml` (`.github/workflows/pr-title.yml:6`), so a scope with no label is the one scope that the check refuses.
  The base calls `delivery_title` at `src/devops_cli/roadmap/implement/implement_phases.py:625` and `:629`, and that function keeps the scope of the issue title at `src/devops_cli/roadmap/stage/stage_change.py:3637`.
- **Read the label names in `_describe` from the new tree and pass them to `_title`**: the tree reads the file of the commit with `src/devops_cli/roadmap/phases/publish.py:157`, so the rule needs no network call and no second read, and `_title` stays a function of its arguments, which the test of the issue calls with a label list.
- **Give the five special scopes to `title_labels` as declared labels**: the check accepts `ci`, `deps`, `docs`, `main` and `spec` in every repository, with or without a label (`.github/workflows/pr-title.yml:6`), and `main` has no `scope/main` label in this repository (`grep -n 'scope/main' .github/labels.yml` printed no line).
  The label names of `valid_scope_labels` are the declared names plus `scope/<scope>` for each of the five, so `title_labels` names a scope only when the check refuses it.
- **Use `title_labels` of `src/devops_cli/roadmap/title_labels.py` for the label rule**: it returns `undeclared_scope` for a scope with no declared label (`src/devops_cli/roadmap/title_labels.py:37`), and intake reads the same function at `src/devops_cli/roadmap/intake/intake.py:684`, so the two jobs cannot disagree on the scopes that the repository declares.
- **Remove the scope with a new `scopeless_title` of `src/devops_cli/roadmap/commit_title.py`**: the pattern `_HEAD_SCOPE` at `src/devops_cli/roadmap/commit_title.py:28` removes the scope and keeps the summary, and `fitted_title` at `:59` calls it, so one function serves the long title and the refused scope.
- **Keep the summary and the other rules of `_title`**: the issue forbids a change of the summary, and the type of the changed paths, the rule of the closing keyword and the limit of commitizen at `src/devops_cli/roadmap/implement/implement_phases.py:635` to `:641` stay as they are.
  A scope removal shortens the title, so it runs before the length check and never makes a title longer.

## Rejected alternatives

- **Read `.github/labels.yml` inside `_title`**: the new tree is the only reader of the file of the commit (`src/devops_cli/roadmap/phases/publish.py:157`), and a call of it in `_title` would need a repository and a commit in the unit test, which gives `_title` a label list instead.
- **Read the labels from the GitHub API**: it adds a network call and a token permission that the issue forbids, and the new tree already holds the file at `HEAD:.github/labels.yml`.
- **Copy the pattern `_HEAD_SCOPE` into `implement_phases.py`**: the pattern is private to `src/devops_cli/roadmap/commit_title.py:28`, so a copy would drift from `fitted_title`, which removes the same scope for a long title.
- **Add a second scope rule in `implement_phases.py`**: `title_labels` already names an undeclared scope (`src/devops_cli/roadmap/title_labels.py:37`), and intake reads it at `src/devops_cli/roadmap/intake/intake.py:684`, so a second rule could refuse a scope that intake accepts.
- **Rely on `fitted_title` alone**: it removes the scope only above 72 characters (`src/devops_cli/roadmap/commit_title.py:57`), and the title `test(test): mock HTTP in the IPv6 zone probe test` has 49 characters, so the scope stays.
- **Change `delivery_title` of `src/devops_cli/roadmap/stage/stage_change.py:3637`**: #8039 rewrites that module before this change, and the open row calls the same function at `src/devops_cli/roadmap/open_row.py:194` with the rule that `docs/CLUSTER.md:70` states, so a change there reaches two jobs and conflicts with #8039.
