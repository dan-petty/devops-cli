# Tasks

## 1. Read each GitHub remote form as one repository address

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/k8s/app_sources.py`, `tests/docs/test_vue_pages.py`, `tests/support/docs_site.py`. Changes: `tests/docs/test_vue_pages.py`, `src/devops_cli/docs/vue_pages.py`.

- [ ] 1.1 Write the failing test first in `tests/docs/test_vue_pages.py`, named `test_each_github_remote_form_gives_the_repository_address`. Use `write_files` from `tests/support/docs_site.py` and `_stub_git(process_fake, origin=...)` (`tests/docs/test_vue_pages.py:63-76`) to give a repository with no `repo_url` and no `site_url` in `zensical.toml`, build it with `build_vue_docs_site`, and read `index.html`. Parametrize the remote over the three GitHub forms of `example/demo` (the scp form, the `ssh` URL form with the user `git` on the host `github.com`, and the `https` URL form) and over `https://gitlab.example.com/example/demo`. For the three GitHub forms assert the head `og:url` `https://example.github.io/demo/`, the link `Report a mistake` whose address starts with `https://github.com/example/demo/issues/new`, and the link to the repository `https://github.com/example/demo`, with no link of the scheme `ssh`. For the remote of another host assert no `og:url` and no link `Report a mistake`. On the base, only the `ssh` URL case fails: the head holds no `og:url` and the links to the repository keep the `ssh` address.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py -k each_github_remote_form` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/docs/vue_pages.py`, make `_normalize_repo_url` call `normalize_git_url` of `devops_cli.k8s.app_sources` and delete its own scp prefix rule and its `.git` and end-slash rule (`src/devops_cli/docs/vue_pages.py:200-204`). Import `normalize_git_url` at the top of the module with the other imports. Do not change `_pages_address`, `_site_address`, `_infer_repo_metadata`, `src/devops_cli/k8s/app_sources.py`, `src/devops_cli/docs/site.py`, a document or a manifest, and add no dependency.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
  - Verification: `$ uv run ruff check src/devops_cli/docs/vue_pages.py tests/docs/test_vue_pages.py`
  - Verification: `$ uv run mypy src/devops_cli/docs/vue_pages.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12285-parse-ssh-remotes-as-github-repos/specs/docs-site/spec.md`. Changes: none.

- [ ] 2.1 Run the tests of the Vue site and of the git sources of the Applications, because the build now imports `normalize_git_url`.
  - Verification: `$ uv run pytest -n 4 tests/docs/ tests/k8s/test_app_sources.py`
- [ ] 2.2 Prove that the change and the specs are valid. Both commands pass on the base too.
  - Verification (regression guard): `$ uv run devops openspec validate 12285-parse-ssh-remotes-as-github-repos --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12285-parse-ssh-remotes-as-github-repos` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/docs/test_vue_pages.py` on `main` and post the pass count of the file in one comment on #12285, with the line `<!-- devops-roadmap-agent-result -->`. Every test of the file should pass, including the `ssh` URL remote case.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
