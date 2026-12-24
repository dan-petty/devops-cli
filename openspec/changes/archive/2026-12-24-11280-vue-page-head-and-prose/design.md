# Design

## Decisions

- **One description for the site.** Each page has the text of `site_description`. The first text of a page is often a list of badges or a table, so it is a poor summary.
- **`extra.og_image` holds the absolute URL of an image.** `[project.extra]` is the table of Zensical for the values of a site. The build copies no image, so the list of files of a site does not change.
- **No empty tag.** A repository with no `zensical.toml` gets only `og:type`, `og:title` and `twitter:card`.
- **A name is a word.** The title test looks for the site title and a space. A heading such as `devops-client` still gets the site title.
- **The same options for the renderer and for the check of raw HTML tags.** Both read an alert as an alert, so the check gives the correct line of a tag.
- **One style for the five alerts.** The title names the kind, so the kind does not depend on a color.

## Rejected alternatives

- The preset `gfm-like2`: it also changes task lists and the strikethrough of a single tilde.
- `display: inline-block` on each image of the page: an image outside a paragraph keeps its layout.
