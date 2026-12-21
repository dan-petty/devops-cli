# Proposal: #10930

## Why
`devops docs site build` publishes each root document of `SITE_ROOT_DOCUMENTS` that a repository holds, and a repository cannot leave one out (#10930). The Pages site of dan-petty/resume is a resume for a reader outside the project, but its navigation shows the pages of `AGENTS.md`, `CHANGELOG.md` and `CONTRIBUTING.md`. This is criterion 2 of dan-petty/resume#9, which that repository cannot meet with its own files.

## What Changes
- `src/devops_cli/project/profile.py`: the project profile gets the table `docs` with the key `unpublished`, a list of file names.
- `src/devops_cli/docs/site.py`: `unpublished_root_documents` reads the key and refuses a name that is not a root document of the site, and the name `README.md`. `published_root_documents` gives the other root documents. `stage_site` (the Zensical renderer) stages and needs only these.
- `src/devops_cli/docs/vue_pages.py`: `_discover_markdown_files` takes the root documents from `published_root_documents`.
- `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`: the text of the refusal, and the help of `devops docs site` and of `devops docs site build`.
- `docs/SDLC.md`, `docs/commands/docs.md`, `docs/CLI_REFERENCE.md`, `CONTEXT.md`: the key and an example. `docs/SDLC.md` also says to remove a left-out document from `.nav.yml`, and that a project file that is not valid stops the build, because the build now reads the profile.
- `tests/docs/test_site_unpublished.py`, `tests/project/test_profile.py`: the tests.

## Capabilities
- Modified: `docs-site`, `project-profile`.

## Impact
A repository that names no document gets the same site as before: the default of the key is an empty list, and devops-cli names no document. A repository of the shared Pages workflow leaves a document out with 2 lines in `.devops/project.toml`. The left-out document has no page, no navigation entry and no search entry, and a link to it goes to the file on GitHub at the build commit. The change fits one pull request. dan-petty/resume sets the key in a pull request of its own.

## Feasibility
- `_discover_markdown_files` in `src/devops_cli/docs/vue_pages.py` adds each name of `SITE_ROOT_DOCUMENTS` that is a file. `_build_nav_tree` puts each page that `.nav.yml` does not list into the group "Additional pages", so the navigation file cannot remove a page.
- `build_vue_docs_site` gives the set of the published files to `_GitHubLinks`, and `stage_site` reads it from the staged files. So a root document that is not staged gets a GitHub link with no more code. The new tests show it for the two renderers.
- `resolve_profile` (`src/devops_cli/project/profile.py`) is the one reader of `.devops/project.toml`, and its model refuses an unknown key. The new key needs one model with one field.
- The new tests fail before the change (an import error and 2 failures of the profile tests) and pass after it.

## Existing Tool Considered
- **awesome-nav (`.nav.yml`)** sets the order and the groups of the navigation. It does not remove a page from the build, and the Vue renderer adds each page that the file does not list.
- **`exclude_docs` of MkDocs.** Zensical 0.1.7 accepts the setting in its config (`zensical/config.py`); this change did not measure its effect. It is a setting of the Zensical renderer only, and `stage_site` also needs the file of each root document, so it does not meet the criteria for the Vue renderer.
- No library is necessary: the change filters a tuple of 8 names with a list of the profile. The code is about 30 lines.
