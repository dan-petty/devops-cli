# Proposal: #10937

## Why
Each site that `devops docs site build --renderer vue` builds has the generic page shell of the UI bundle: a card for the name of the site, outline buttons in the color of the Hummingbird theme, a sidebar with a label "Documentation" and text in the font of the system (#10937). The shared Pages workflow builds the site of each repository with this renderer, so each of those sites has a look that the design spec does not describe. The owner reported the look of `https://dan-petty.github.io/resume/` on 2026-12-21 and named the concept "phosphor session" as the look of each page. #10917 put the components of that concept into `src/devops_cli/design/css/phosphor.css`.

## What Changes
- `src/devops_cli/design/css/docs-site.css`: a new hand-written stylesheet for the page, the navigation, the reading text, the tables and the footer. It reads only token variables.
- `src/devops_cli/design/export.py`, `src/devops_cli/design/__init__.py`: `docs_site_css()` gives the token layers, `phosphor.css` and the new stylesheet as one text.
- `src/devops_cli/docs/vue_pages.py`: `_render_page_html` writes the menu bar, the section rule and the 88x31 button of the phosphor layer. Each code block is a screen panel, and each table is in a scroll box. Each box that scrolls to the side takes keyboard focus and has the role `region` and a name. The home page is the first entry of the default navigation. The title of a page starts with its first heading. A site with one page has no search field, and it has no navigation unless the navigation holds an external link. The build writes `assets/design/site.css`, and each page loads the font link of docs/DESIGN.md.
- `tests/docs/test_vue_pages.py`, `tests/docs/test_vue_site_layout.py`: tests of the markup, of the stylesheet and of the layout in Google Chrome.
- `docs/DESIGN.md`: one row in "Rules for each target".

## Capabilities
- Modified: `docs-site`.

## Impact
Each site of the shared Pages workflow gets the new frame at its next Pages run after the merge, because the workflow installs devops-cli from `main`. No repository changes a file. The pages keep their paths, their heading anchors and `search-index.json`. The 404 page and the Zensical site of devops-cli do not change (#10918 owns the Zensical site). The change fits one pull request.

A page now loads one stylesheet from another host: the Google Fonts link that docs/DESIGN.md gives each web target. Each font stack has system fonts after the Source face, so a page with no network keeps its layout.

The UI bundle does not change, and this change does not build it again (#10939). The bundle keeps its rules for the old shell classes, which no page of the renderer uses now.

## Feasibility
- `rg -n "docs-shell|docs-sidebar|docs-prose" src/devops_cli/docs` found the old shell only in `_render_page_html` of `vue_pages.py`.
- The stylesheet of the bundle puts its rules for elements, components and utility classes in the cascade layers `theme`, `base`, `components` and `utilities`. Its rules outside a layer name only classes of the report pages and of the old shell, and a page of the new frame holds none of those classes. A rule outside a layer wins against each rule in a layer, so a stylesheet that loads after the bundle sets the look with no change of the bundle.
- The search widget mounts into the element `devops-docs-search`, and the theme switch mounts into `devops-theme-switcher`. Each of the two reads only its own element, so the frame can move them into the menu bar.
- A build of the site of dan-petty/resume with the change shows the frame in the light and the dark theme at 1280 px and 400 px, with no sideways scroll.

## Existing Tool Considered
- **Zensical**, the renderer of the devops-cli docs site. It needs `zensical.toml` and a theme setup in each repository, and the shared Pages workflow uses the Vue renderer so that a repository needs no config. Not used here.
- **The components of `phosphor.css`** (#10917). Used: the frame adds no second menu, rule, panel or button.
- **The UI bundle** (ADR 0075). Used for the search field and the theme switch. Its page shell is not used, because a change of its look needs a build of the bundle.
