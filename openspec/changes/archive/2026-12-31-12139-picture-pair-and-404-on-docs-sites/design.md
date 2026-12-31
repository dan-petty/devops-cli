# Design

## Context

The Vue renderer sets `html: False`, so a page can put no HTML into a site. That limit stays: a page of a repository must not run a script on the domain of its site. GitHub Pages gives the file `404.html` of the root for each address that a site does not hold, and it does not redirect, so a relative link of that file fails below the first level.

## Goals / Non-Goals

**Goals:**

- Show one Markdown block as a picture in the theme of the page, on GitHub and on a docs site.
- Give each of the four small faults its cause as the place of the correction.

**Non-Goals:**

- Accept another HTML tag or another form of the block.
- Change a chart, a token or a page of another repository.
- Change the preview card of the repository on GitHub. A person uploads it in the settings of the repository.

## Decisions

- **The renderer writes its own markup.** A block rule reads the four lines and keeps two paths, the size and the alt text. The page gets two `<img>` elements with escaped values, and no part of the block goes to the page as HTML.
- **Only a file of the site.** Each path is a relative path of an image file that is in `docs/`. An address of another host, a root path, a link out of `docs/` and a file of `docs/agent/` leave the block as raw HTML, so the strict build stops at its line.
- **Two images and one stylesheet rule.** A `<picture>` element reads only the setting of the system, so it cannot follow the theme switch. The stylesheet hides one image with the same selectors as the tokens. Each image has `loading="lazy"`, and a browser does not load a lazy image that has no box. The page needs no script.
- **The address of the site.** `site_url` of `zensical.toml` gives it. When the setting is absent, the build uses the address that GitHub Pages gives the repository. The 404 page, the link to report a mistake and the link preview read this one value.
- **The 404 page has no link to report a mistake.** The address of that page is a text that the reader entered, and rule P7 permits no such text in the link.
- **The link fills the bug form.** devops-cli permits no blank issue, so GitHub can drop the text of `body`. GitHub fills a field of a form by its `id`, and the build reads this `id` from the form of the repository.
- **No SVG picture.** An SVG file can run a script when a reader opens its own address on the site.
- **The names of the instructions for agents are in the code.** `docs.unpublished` is a setting of one repository, and it accepts root documents of the site only. The rule holds for each repository, so a setting in each one would be a copy of the same line. The setting still accepts the names, because a project file can hold `AGENTS.md` today.
- **`1lh` for a band.** The unit is the line height of the panel, so each font size gets its own band. `min()` with the token keeps the scan lines of the dark theme at 1 px.

## Rejected alternatives

- **An allowlist of tags in an HTML sanitizer.** It permits more than the one block, and it adds a dependency.
- **A `base` element in the 404 page.** It changes each link of the page with a fragment also, such as the link to the main part.
- **A new token for the height of a band.** A token cannot know the line height of the text that a panel holds.

## Risks / Trade-offs

- A repository with a domain of its own and no `site_url` gets the address of GitHub Pages in its head. GitHub redirects that address to the domain, but the links of its 404 page start at the wrong path.
- GitHub can show the list of issue forms when a repository permits no blank issue and has no `bug_report.yml` with a text area. The text of the link is then lost.
