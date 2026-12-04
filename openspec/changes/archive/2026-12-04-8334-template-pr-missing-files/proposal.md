# Proposal: #8334

## Why

The onboard round of the Service opened the pull request "ci: add the files of the repository template" in eight repositories (#8334). Seven conflicted with the default branch, and the pull request of one repository showed 325 files. The owner closed all eight, and the round opens a new one at the next run. Two faults combine:

- The commit that row 9 writes takes the old head of the pull request as its parent, but its tree is the current default tree plus the template files. GitHub diffs against the old merge base, so each later commit of the default branch shows as content of the pull request.
- Row 9 writes the rendered text over each differing file that is not in `_skip_if_exists`, such as `AGENTS.md`, `.github/CODEOWNERS` and `openspec/config.yaml`. The merge would replace the rules of the repository with generic text.

## What Changes

- Row 9 writes only the baseline files that the default branch lacks. A file that the repository holds keeps its text, also when it differs from the render, and the output lists it under the kept files.
- Each commit of row 9 has the head of the default branch as its parent. An older branch moves to it with a forced update.
- An open pull request needs a write only when the branch lacks a missing file or holds it with other text, or when the pull request changes a file that is not a missing file. A new commit on the default branch alone gives no write. A compare of the default head with the branch head names the files of the pull request.
- The fake GitHub of the tests stores the parents of a commit and answers the compare of two commits.
- `docs/repos/onboard.md` describes the rule. The obsolete requirement about `copier update` after an overwrite and its live test are removed.
- The second `copier copy` render (`repository_owned`) is removed: row 9 checks each missing file with `path_exists_at`, so a link or a folder at any template path counts as held. This also saves one Copier clone and render for each run.

## Capabilities

- `repos-onboard` (modified): row 9 writes missing files only, the branch is the default head plus one commit, and a commit on the default branch alone gives no write.

## Impact

- `devops repos onboard`, its drift check and the `onboard` row of the Service: a repository that differs from the render only in files that it holds is `present` for row 9, so it counts no drift for that row.
- Row 9 reads one compare of the default head with the head of an open pull request, and no tree of the two heads.
- The files of a template version are updated by Renovate with `copier update`, which merges the tags in 3 ways. The render of row 9 is at `_commit` of `.copier-answers.yml`, so a file that differs from it holds a local change, and an overwrite would destroy it.

The change fits one pull request.

## Feasibility

- `devops gh issue view 8334` gives the evidence of the closed pull requests: #8284 of devops-cli had 2 commits and 325 files, and a diff of the default head against the branch head showed 3 files.
- #7883 (merged) already keeps the files of `_skip_if_exists` and restores them on an open pull request. `origin/main` code of `template_row` still sets `parent = head or default_head` and writes `update <path>` for each differing file that is not owned.
- `check_answer_flags` refuses `--template-ref` when it differs from `_commit`, and `resolve_ref` takes `_commit` first, so with an answers file the baseline is the render at the recorded version. A file that differs from it holds a local change, so no safe update exists that row 9 could write. Without an answers file, the repository has no recorded version and the file stays too.
- The failing run of the new tests on the code of `origin/main`: 7 tests fail, among them the check of the commit parent (`['c101'] == ['cnext']`) and the keep of `AGENTS.md`, `.github/CODEOWNERS` and `openspec/config.yaml`.

## Existing Tool Considered

Copier `copier update` (MIT, https://github.com/copier-org/copier), in use by Renovate: it merges a new tag in 3 ways, keeps local text, and leaves conflict markers where the template changes the same lines as a local change. The change deletes the overwrite code of row 9 and builds no baseline renderer for the recorded version.
