# Proposal: #11280

## Why

A page of the Vue docs site has no description and no Open Graph tags, so a shared link shows no authored summary. The badges of one paragraph stand in a column. A GitHub alert shows its marker as text. A page whose first heading holds the site name shows that name two times in its title.

## What Changes

- The head of each page holds a description and Open Graph tags from `zensical.toml`. An image tag is there only when `extra.og_image` names an image.
- The title of a page adds the site title only when the heading does not start or end with it.
- The images of one paragraph stand in a row. An image that is wider than the text has the width of the text, as before.
- The renderer reads a GitHub alert with the `alerts` option of `markdown-it-py`, and the site stylesheet gives it a style from the design tokens.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: one requirement for the title changes. Three requirements are new: the preview tags, the images of a paragraph and the alerts.

## Impact

- `src/devops_cli/docs/vue_pages.py` and `src/devops_cli/design/css/docs-site.css`.
- `docs/DESIGN.md` and `docs/SDLC.md`.
- Each repository that uses the shared Pages workflow gets the change. The build writes the same files as before.

## Feasibility

**Premise verdict:** holds. The published home page shows each of the four faults. `zensical.toml` already holds `site_description` and `site_url`.

## Existing Tool Considered

The installed `markdown-it-py` 4.3.0 has the option `alerts`, so no parser and no plugin is necessary. The tags of the head are seven lines of HTML, so no library is necessary.
