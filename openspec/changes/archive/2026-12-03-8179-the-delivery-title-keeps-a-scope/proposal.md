# Proposal: #8179

## Why

The implement job writes the delivery title of a pull request with the scope of the issue title, and
the title check `PR title / Semantic PR title` of the same repository refuses a scope that
`.github/labels.yml` declares no label for (#8179). No job repairs a title, so the item stops and a
person renames the pull request. The watch row stopped item #8128 for this cause: the implement job
opened the draft #8151 with the title `test(test): mock HTTP in the IPv6 zone probe test`, the check
failed, and a person renamed the pull request at 05:29Z. Intake named the same scope in its reason
comment on #8128: "Scope: none. The title has the scope `test`, and .github/labels.yml declares no
scope/test label." The title `test(test): mock HTTP in the IPv6 zone probe test` has 49 characters,
so `fitted_title` keeps its scope.

## What Changes

- `_title` of `src/devops_cli/roadmap/implement/implement_phases.py` writes the delivery title with
  no scope when the title check of the target repository refuses the scope of the issue title.
- A scope is valid when the label file of the target repository declares the label
  `scope/<scope>`, or when the scope is one of `ci`, `deps`, `docs`, `main` and `spec`. The new
  function `valid_scope_labels` gives `title_labels` the label names of that rule, so the delivery
  title and intake read one rule.
- `_describe` reads the label names of the label file from the new tree and passes them to
  `_title`, so the rule needs no network call and no second read.
- `scopeless_title` of `src/devops_cli/roadmap/commit_title.py` removes the scope of a title, and
  `fitted_title` calls it, so one function holds the removal.
- The type of the changed paths, the summary of the plan, the rule of the closing keyword and the
  limit of commitizen stay as they are.
- `docs/roadmap/implement.md` states the rule of the scope.
- The behavior of a roadmap job is what a consumer observes, so the change carries a spec delta: it
  modifies the requirement "The delivery title takes the type of the changes and fits the first
  line" of the capability `roadmap-implement-job/pull-request`.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job`: the requirement "The delivery title takes the type of the changes and
  fits the first line" of the capability `roadmap-implement-job/pull-request` states that the title
  drops a scope that the title check of the target repository refuses.

## Impact

- The implement job: a delivery title loses a scope that the title check of the target repository
  refuses, so the check passes and no person renames the pull request.
- Items whose issue title has a scope with no `scope/*` label: their next delivery draft gets the
  title with no scope.
- No command name, no option, no setting and no message of the CLI changes.
- The open row of the roadmap Service writes its own delivery title at
  `src/devops_cli/roadmap/open_row.py:194`, and its rule stays as `docs/CLUSTER.md:70` states it.

## Feasibility

The premise holds at the base commit `a41f5c625049e26489ed67fd66d9a63b6f8739e5`, and the branch
holds the scaffold commit `80d25675e` of the run.

- The probes of the run confirm the paths of the issue, word for word: "The path `src/devops_cli/roadmap/implement/implement_phases.py` is a file of the staging commit.", "The path `src/devops_cli/roadmap/stage/stage_change.py` is a file of the staging commit.", "The path `.github/workflows/pr-title.yml` is a file of the staging commit.", "The path `.github/labels.yml` is a file of the staging commit.", "The path `src/devops_cli/roadmap/title_labels.py` is a file of the staging commit." and "The path `tests/roadmap/implement/test_roadmap_implement_title_sync.py` is a file of the staging commit."
- The function that writes the title is `_title`: `grep -n "def _title" src/devops_cli/roadmap/implement/implement_phases.py` printed `619:def _title(item: Item, summary: str | None, changed: tuple[str, ...], step: str) -> str:`, and the function calls `delivery_title` at `:625` and `:629`.
- `grep -n "def delivery_title" src/devops_cli/roadmap/stage/stage_change.py` printed `3637:def delivery_title(`, and its text keeps the scope of the issue title, so the scope `test` reaches the check.
- The check refuses that scope: the `scopes` input of `.github/workflows/pr-title.yml` holds 48 scopes (`sed -n '/scopes: |/,$p' .github/workflows/pr-title.yml | tail -n +2 | sed 's/^ *//' | grep -c .` printed `48`), and `.github/labels.yml` declares 47 `scope/*` labels (`grep -c 'name: "scope/' .github/labels.yml` printed `47`).
- The scope `main` is the one scope of the check with no label: `grep -n 'scope/main' .github/labels.yml` printed no line and exited 1. The list holds `tests` (`grep -n 'name: "scope/tests"' .github/labels.yml` printed `148:- name: "scope/tests"`) and no `test` (`grep -n 'name: "scope/test"' .github/labels.yml` printed no line and exited 1).
- The special scopes come from the check: `.github/workflows/pr-title.yml:6` states "the scope/* labels of .github/labels.yml, and ci, deps, docs, main and spec of every repository."
- `title_labels` names an undeclared scope: `grep -n "undeclared_scope" src/devops_cli/roadmap/title_labels.py` printed `37:    undeclared_scope: str | None = None` and the text of the function at line 73, and intake calls the function at `src/devops_cli/roadmap/intake/intake.py:684`.
- The scope removal exists for a long title: `grep -n "_HEAD_SCOPE\|def fitted_title" -A 4 src/devops_cli/roadmap/commit_title.py` printed `28:_HEAD_SCOPE: Final[re.Pattern[str]] = re.compile(r"^([a-z]+)\([^()]*\)")` and `59:    return _HEAD_SCOPE.sub(r"\1", title)`, and the removal runs only above 72 characters.
- The labels file is readable from the new tree: `src/devops_cli/roadmap/phases/publish.py:157` gives `def text(self, path: str) -> str | None:`, which returns the text of `HEAD:<path>` or None for a path that the tree does not hold.

The first checks that the implementation runs against the real system:

- `uv run devops ci test tests/roadmap/implement/test_roadmap_implement_title_sync.py tests/roadmap/test_roadmap_commit_title.py` runs the new tests of the title and of the scope removal.
- `uv run devops ci test tests/roadmap/implement/test_roadmap_implement_title_sync.py` runs the tests of `_title` alone.
- `uv run devops ci docs` checks the document of the implement job against the code.

## Existing Tool Considered

The alternatives block of 2026-12-03 in the issue body records the verdict `none` and names
`conventional-changelog/commitlint` as the tool it found: commitlint validates a scope against a
declared list (`scope-enum`) and rewrites no title, so it cannot repair a delivery title, and the
repository already checks the title with `cz check` and the check `Semantic PR title`. The change
keeps the rule in `src/devops_cli/roadmap/title_labels.py` and
`src/devops_cli/roadmap/commit_title.py`, and it deletes no internal code. Its written cost is
about 20,000 tokens and 30 minutes to build, keep and fix. This change builds its own tool.

## Dependencies

- #8039: Rewrites `src/devops_cli/roadmap/stage/stage_change.py`, which holds `delivery_title`, the
  function that `_title` calls, so it merges first and no two pull requests change the same code.
