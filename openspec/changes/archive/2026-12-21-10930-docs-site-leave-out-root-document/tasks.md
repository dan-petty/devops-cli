# Tasks

## 1. The key of the profile (behavior)

Kind: behavior. Reads: `src/devops_cli/project/profile.py`.
Changes: `src/devops_cli/project/profile.py`, `tests/project/test_profile.py`.

- [x] 1.1 Add the failing tests: the project file gives `docs.unpublished` with its source, the full profile holds the empty default, and a value that is not a list is refused.
  - Verification: `$ uv run pytest tests/project/test_profile.py`
- [x] 1.2 Add the model `DocsProfile` and the field `docs` of `ProjectProfile`.
  - Verification: `$ uv run pytest tests/project/test_profile.py`

## 2. The site without the named documents (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/site.py` (`stage_site`, `_copy_pages`, `_GitHubLinks`), `src/devops_cli/docs/vue_pages.py` (`_discover_markdown_files`, `build_vue_docs_site`).
Changes: `src/devops_cli/docs/site.py`, `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/lang/en/messages.py`, `tests/docs/test_site_unpublished.py`.

- [x] 2.1 Add the failing tests: the strict Vue build with `AGENTS.md` left out has no page, no navigation entry and no search entry for it, and the link to it is a GitHub link; a project file that names no document gives the same files as no project file; the Zensical stage skips the named documents and does not need their files; each renderer refuses `NOTES.md`, `docs/guide.md` and `README.md` before it writes a file.
  - Verification: `$ uv run pytest tests/docs/test_site_unpublished.py`
- [x] 2.2 Add `unpublished_root_documents` and `published_root_documents`, and use them in `stage_site`, `_copy_pages` and `_discover_markdown_files`.
  - Verification: `$ uv run pytest tests/docs/test_site_unpublished.py tests/docs/test_site.py tests/docs/test_vue_pages.py`
- [x] 2.3 Add the tests of the edge cases: a project file that is not valid stops each renderer with `ConfigurationError`, and the Vue site drops a `.nav.yml` entry of a left-out document.
  - Verification: `$ uv run pytest tests/docs/test_site_unpublished.py`

## 3. Documents (documentation)

Kind: documentation. Changes: `src/devops_cli/lang/en/help.py`, `docs/commands/docs.md`, `docs/SDLC.md`, `CONTEXT.md`.

- [x] 3.1 Name the key in the help of `devops docs site` (the row of `docs/CLI_REFERENCE.md`) and of `devops docs site build`, in the docs site section of `docs/SDLC.md` with an example, and in the term "Project profile". Write `docs/commands/docs.md` again.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- dan-petty/resume sets `docs.unpublished` for `AGENTS.md`, `CHANGELOG.md` and `CONTRIBUTING.md` in a pull request of its own, after a release of devops-cli holds this change. This is criterion 2 of dan-petty/resume#9.
- A second agent in a separate session compares the navigation of `https://dan-petty.github.io/resume/` with the acceptance criteria of #10930 in one comment, after that pull request and the next Pages run.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
