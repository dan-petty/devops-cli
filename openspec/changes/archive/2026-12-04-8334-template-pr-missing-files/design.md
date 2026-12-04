# Design

## Decisions

- Row 9 writes only the files that `_file_states` finds missing on the default branch, at the head commit that it reads first, which is also the base of the tree. Only a 404 for a path makes it missing, for each template file: a link, a folder or a file that reads as no text counts as held. Each file that it finds with other text is returned as kept. The second `copier copy` render and `Baseline.repository_owned` are removed: the check of each missing file with `path_exists_at` replaces them and covers each path, not only the files of `_skip_if_exists`.
- The commit of row 9 takes the head of the default branch as its parent and its tree. The branch moves with a forced update, so the pull request is the default head plus one commit.
- An open pull request is stale when the branch lacks a missing file or holds it with other text, or when `GET /repos/<repo>/compare/<default head>...<branch head>` names a file that is not a missing file. The compare is a diff against the merge base, as the pull request shows it, so a commit on the default branch alone changes nothing in it. A file with the status `added` reads as `remove <path>`, any other status as `restore <path>`.
- Updates of a file are left to Renovate with `copier update`, a 3-way merge that keeps local text and leaves inline conflict markers where the template changes the lines of a local change. `check_answer_flags` forces `--template-ref` to equal `_commit`, so the baseline is the render at the recorded version. A differing file therefore always holds a local change, and a "safe update" rule has no case.

## Rejected alternatives

- Writing the file when it equals the baseline of the recorded version: `resolve_ref` in `src/devops_cli/github/onboard/baseline.py` renders at `_commit` already, so a file that equals it is not differing, and a file that differs is a local change. The rule would never write.
- Keeping the tree comparison `_branch_drift` of the two heads: after a commit on the default branch alone, each file of that commit differs between the heads, so each round would write a new commit.
- Resetting the branch on each round: a new commit on the default branch alone would give a force push and a new head, which restarts the checks of the pull request.
