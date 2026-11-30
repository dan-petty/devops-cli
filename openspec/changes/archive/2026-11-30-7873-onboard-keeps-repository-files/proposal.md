# Proposal: #7873

## Why

Row 9 of `devops repos onboard` writes each rendered template file that differs from the file of the repository (#7873). It then replaces two groups of files that it must not write. The first group is the files that `_skip_if_exists` of `copier.yml` gives to the repository, such as `version.txt`, which release-please writes. A repository with releases gets version `0.0.0` again. The second group is each file of the template repository itself: row 9 replaces its reusable workflows with callers of an older release, and row 11 can merge that pull request. The Service runs row 9 with writes for each repository of `service.repos`.

## What Changes

- The baseline renders the template a second time, into a folder that holds each file of the first render with a marker text. The files that keep the marker are the files that Copier writes only into a folder that lacks them.
- Row 9 does not write such a file when the repository holds it. It writes it when the repository lacks it. It restores the file of the default branch on an open template pull request that changes or deletes it. The output lists each held file that differs under the kept files.
- A repair that has no file to write commits the tree of the default branch with no tree write, and row 11 does not merge that pull request.
- Rows 9 and 11 of `github.template_repository` are `skipped`, with a reason, also when the repository has a new name that the setting does not hold.
- `docs/repos/onboard.md` describes both rules.

## Capabilities

- `repos-onboard` (modified): row 9 keeps the files that the repository owns and writes no empty tree, row 11 merges no pull request that adds no file, and rows 9 and 11 skip the template repository.

## Impact

- `devops repos onboard`, its drift check and the `onboard` row of the Service read `GET /repos/<template>` for each repository with another name, and run `copier copy` two times for each baseline. One render of the template at v0.2.0 took 2.1 s.
- The template repository reports rows 9 and 11 as `skipped`, so the drift check counts no drift for them.
- Row 10 of the template repository gets no check name from a template pull request. It keeps each live required check.
- #7411 stays: a differing file that the template owns still gets the rendered text.

The change fits one pull request.

## Feasibility

- `uv run devops repos onboard dan-petty/github-workflows --plan --only 9` on `origin/main` at `9f81e4411` listed `update .github/renovate.json`, `update .github/workflows/pr-title.yml`, `update .github/workflows/release.yml`, `update .pre-commit-config.yaml`, `update .release-please-manifest.json` and `update version.txt`.
- `copier.yml` of dan-petty/github-workflows lists five files in `_skip_if_exists`, and the section "Owners" of its `templates/README.md` gives them to the repository.
- Copier 9.19.1 keeps such a file when the folder holds it, also with `--overwrite`: `_solve_render_conflict` of `copier/_main.py` asks `match_skip` before `overwrite`, and `match_skip` renders each pattern through Jinja.

## Existing Tool Considered

Copier (MIT, https://github.com/copier-org/copier), in use. It applies `_skip_if_exists` itself, so devops-cli holds no list of the files and no rule of their patterns. The change deletes no internal code.
