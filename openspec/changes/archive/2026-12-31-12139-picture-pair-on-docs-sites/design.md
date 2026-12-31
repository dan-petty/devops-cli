# Design

## Context

The Vue renderer sets `html: False`, so a page can put no HTML into a site. That limit stays: a page of a repository must not run a script on the domain of its site.

## Goals / Non-Goals

**Goals:**

- Show one Markdown block as a picture in the theme of the page, on GitHub and on a docs site.

**Non-Goals:**

- Accept another HTML tag or another form of the block.
- Change a chart, a token or a page of another repository.
- Change the preview card of the repository on GitHub. A person uploads it in the settings of the repository.

## Decisions

- **The renderer writes its own markup.** A block rule reads the four lines and keeps two paths, the size and the alt text. The page gets two `<img>` elements with escaped values, and no part of the block goes to the page as HTML.
- **Only a file of the site.** Each path is a relative path of an image file that is in `docs/`. An address of another host, a root path, a link out of `docs/` and a file of `docs/agent/` leave the block as raw HTML, so the strict build stops at its line.
- **Two images and one stylesheet rule.** A `<picture>` element reads only the setting of the system, so it cannot follow the theme switch. The stylesheet hides one image with the same selectors as the tokens. Each image has `loading="lazy"`, and a browser does not load a lazy image that has no box. The page needs no script.
- **The address of the site.** `site_url` of `zensical.toml` gives it. When the setting is absent, the build uses the address that GitHub Pages gives the repository. The link preview reads this value, and so do the 404 page and the link to report a mistake (#12142).
- **No SVG picture.** An SVG file can run a script when a reader opens its own address on the site.

## Rejected alternatives

- **An allowlist of tags in an HTML sanitizer.** It permits more than the one block, and it adds a dependency.

## Risks / Trade-offs

- A repository with a domain of its own and no `site_url` gets the address of GitHub Pages in its head. GitHub redirects that address to the domain.
