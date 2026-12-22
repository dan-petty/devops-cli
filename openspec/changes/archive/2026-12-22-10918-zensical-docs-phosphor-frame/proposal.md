# Proposal: #10918

## Why
The docs site of devops-cli (`uv run devops docs site build`, the Zensical renderer) has the token fonts and colors of #8275, but its page frame is the stock frame of the Zensical theme: a header in the sans face with a book icon, tabs with an underline, code blocks as gray boxes and tables with a box border (#10918). The owner named the concept "phosphor session" as the look of each page on 2026-12-21. #10917 put the components of the concept into `src/devops_cli/design/css/phosphor.css`, and #10937 gave the frame to the sites of the Vue renderer. The Zensical site is the last docs site with the old frame. The published site of devops-cli is a site of the Vue renderer: the shared Pages workflow builds it. The Zensical site shows in a local build and in the job Docs Site Build.

## What Changes
- `src/devops_cli/docs/site.py`: the stage writes `phosphor.css` of the design package to `docs/assets/css/phosphor.css` of the staged pages when `extra_css` of `zensical.toml` names that path.
- `zensical.toml`: `extra_css` loads `phosphor.css` between the token files and `theme.css`, and `pymdownx.highlight.css_class` gives each code block the class `phosphor-screen`.
- `overrides/`: `partials/logo.html` is the brand with the block cursor, the block `content` of `main.html` puts the section rule with the kicker `$ cat <path>` above each page, `404.html` is the 404 page frame, and `partials/copyright.html` adds the 88x31 button.
- `docs/assets/css/site/theme.css`: the header and the tabs as the menu bar, the navigation, the headings, the screen panel, the tables, the callouts and the footer, with token variables only. The file divides each token with a length in rem by 1.25, because the theme has a root font size of 125 %.
- `.github/scripts/docs_theme_check.py`: the layout check also opens the documentation overview and fails when a part of the frame is missing or when the open page of the navigation is not in `color.phosphor`.
- `.github/workflows/docs-site.yml`: the path filter holds `phosphor.css` of the design package.
- `tests/docs/`: tests of the stage, of the stylesheet, of the templates and of the frame check.
- `docs/DESIGN.md` (row "Docs site"), `docs/SDLC.md`.

## Capabilities
- Modified: `docs-site`.

## Impact
A local build of the Zensical site and the job Docs Site Build show the new frame after the merge. The published site does not change: the Pages workflow builds it with the Vue renderer, which does not read `zensical.toml`, `overrides/` or `theme.css`. Each page keeps its path, its heading anchors and its search entry. No Markdown file changes. The change fits one pull request.

The theme parts no longer grow in a window from 1600 px, because the root font size stays 20 px. Before the change, the reading text was 19.8 px in a window of 1920 px.

The layout check opens 16 views in place of 12. It took 73 s on the development host with the Mermaid checks, and the step has a limit of 3 minutes.

## Feasibility
- Zensical 0.1.7 with `zensical-ui` 0.0.46 reads `extra_css`, the option `css_class` of `pymdownx.highlight`, and each template of `theme.custom_dir` in place of the template of the theme. A build with the change shows the class `phosphor-screen` on each code block and the kicker `$ cat docs/DESIGN.md` on the page of that file.
- `page.edit_url` of a template holds the path of the source file after `repo_url` and `edit_uri`, so the kicker needs no new build data.
- The 404 page loads its files from the path of the published site (`/devops-cli/`), so a local server at `/` shows it with no stylesheet. The check reads its HTML.
- axe-core cannot compute a text pair on the gradient of a screen panel. A test computes the four text colors of a code block on `color.screen` and `color.band` in both themes. The lowest ratio is 5.03:1.
- `rg -n "phosphor-menu" .venv/lib/python3.15/site-packages/zensical_ui` finds nothing: the header of the theme is one template of 71 lines with its own classes. See "Differences from the concept" in the design.

## Existing Tool Considered
- **`extra_css`, the Markdown extension options and the template overrides of Zensical.** Used for each part: no Markdown extension, no script and no build step of our own.
- **The components of `phosphor.css`** (#10917). Used: the brand, the cursor, the section rule, the screen panel, the 404 page frame, the button and the 88x31 button. `theme.css` holds no copy of a component rule.
- **`docs-site.css`** (#10937). Not used: each of its rules starts with a class of the Vue markup (`docs-site__…`), and the Zensical markup has the classes of its theme. `theme.css` uses the same tokens for the same parts.
- **A copy of `partials/header.html` (71 lines) and `partials/tabs-item.html` (41 lines) with the classes of the menu bar.** Not used: the two templates hold the logic of the theme for the palette, the search, the repository facts and the first page of a tab, and a copy must follow each release of the theme by hand.
- **A Style Dictionary output with lengths in px for this site.** Not used: #10943 changes the token build at the same time, and one block of `theme.css` with a test gives the same sizes.
