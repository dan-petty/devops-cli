# Design: #10930

## Decisions

- **The key is `docs.unpublished` of the project profile.** The profile holds the facts of a repository that devops-cli reads, and `resolve_profile` is its one reader. The name follows the word of the site code and of `docs/SDLC.md` ("the site does not publish").
- **The key holds file names, such as `AGENTS.md`.** A file name is what a person sees in the repository, and `SITE_ROOT_DOCUMENTS` holds the same names.
- **The docs site code checks the names, not the profile model.** `SITE_ROOT_DOCUMENTS` belongs to `devops_cli.docs.site`, so the check is there (`unpublished_root_documents`) and raises `DocsSiteError` (`DOCS_SITE_INVALID`) with the refused names, the project file and the names that the key takes. The profile model checks only the type of the value.
- **`README.md` is refused.** It is the home page of the site. Without it, the Zensical site has no home page, and the Vue site shows a copy of the first other page at its root. A repository that wants a different home page asks for a different change.
- **The two renderers read the key.** One key has one meaning. The Zensical stage skips the document and does not need its file. A `.nav.yml` that lists a left-out document fails the strict Zensical build with the warning of Zensical for a missing page, which is correct.
- **The refusal comes before the first write.** The two builds read the key before they delete or make a folder.

## Rejected alternatives

- **A group of `.nav.yml` or a list of pages not to show.** Rejected: the file sets the navigation only. The page and its search entry stay in the build, and the criteria ask for no page.
- **An option of the command, such as `--exclude AGENTS.md`.** Rejected: the shared Pages workflow of dan-petty/github-workflows runs one command for each repository, so each repository would need a workflow input for a fact of its files. The profile is the place of such a fact.
- **`exclude_docs` in `zensical.toml`.** Rejected: a repository of the Vue renderer has no `zensical.toml`, and the Vue renderer reads only the site name and the repository URL from that file. Two settings for one fact would also drift.
- **Publish a root document only when `.nav.yml` lists it.** Rejected: it changes the site of each repository with a `.nav.yml`, and the criteria ask for the same site when no document is named.
- **Check the names in the profile model.** Rejected: `resolve_profile` reports only the first line of a model error ("1 validation error for ProjectProfile"), so the person would not see the refused name, and the model would hold the list of the site documents a second time.
