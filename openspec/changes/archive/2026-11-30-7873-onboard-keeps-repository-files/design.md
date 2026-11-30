# Design

## Decisions

- Copier decides which files the repository owns. `render_baseline` runs `copier copy --overwrite` two times: into an empty folder, and into a folder that holds each file of the first render with a marker text. The paths that keep the marker are `Baseline.repository_owned`. The second folder holds no `.copier-answers.yml`, because Copier takes the last answers from that file of the destination.
- The first render alone is the content of the template pull request. The agent files are added after the second render, because Copier does not render them.
- Row 9 takes each held file of `repository_owned` out of the baseline of the row. The code of #7310 then restores the file of the default branch on an open template pull request that changes such a file. `_branch_drift` also names a held file that the branch deletes.
- A path of `repository_owned` is lacked only when GitHub answers 404 (`GitHubClient.path_exists_at`), because `get_file_at` reads a link, a folder, a file over 1 MB and bytes that are not UTF-8 as None.
- A repair with no file to write commits the tree of the default head and writes no tree, because GitHub refuses a tree write with no entry (reports: https://github.com/juangadm/pre-post/pull/35). Row 11 does not merge such a pull request, which would only add an empty commit. The pull request stays open until a person or an agent closes it.
- Rows 9 and 11 ask `GitHubClient.is_repository` whether the name of the run or the name in the answer of GitHub is `github.template_repository`. It compares the names, and for other names it reads the present name of the configured repository one time (`CurrentName`). A read that fails makes the row `not readable`, so the row sends no write.

## Rejected alternatives

- Reading `_skip_if_exists` from `copier.yml` at the ref and matching it with `pathspec==1.1.1`: Copier 9.19.1 renders each pattern through Jinja before it matches (`copier/_main.py`, `match_skip` calls `_render_string`), and `copier.yml` of the template already writes `_exclude` patterns with `{% if %}`. An exact copy would need the Jinja context and filters of Copier, whose `regex_search` comes from the GPL3 package that `src/devops_cli/github/onboard/baseline.py` keeps out, and the YAML includes of Copier.
- A second render over the files of the repository: it moves the reads of row 9 into `render_baseline`, and `.copier-answers.yml` of the repository would become an input of that render (`copier/_subproject.py`, `last_answers`). Row 9 would still need the set of skipped paths to restore them on an open pull request.
- Comparing the template repository by its configured name only: GitHub answers an old name of a renamed repository, so a stale `github.template_repository` would let row 9 write over the reusable workflows. `CurrentName` in `src/devops_cli/github/issue_answer.py` exists for this case.
