# Design

## Context

GitHub Pages gives the file `404.html` of the root for each address that a site does not hold, and it does not redirect, so a relative link of that file fails below the first level.

## Goals / Non-Goals

**Goals:**

- Give each of the five faults its cause as the place of the correction.

**Non-Goals:**

- Change a chart, a token or a page of another repository.

## Decisions

- **The address of the site.** The 404 page and the link to report a mistake read the address that the link preview reads (#12139).
- **The 404 page has no link to report a mistake.** The address of that page is a text that the reader entered, and rule P7 permits no such text in the link.
- **The link fills the bug form.** devops-cli permits no blank issue, so GitHub can drop the text of `body`. GitHub fills a field of a form by its `id`, and the build reads this `id` from the form of the repository.
- **The names of the instructions for agents are in the code.** `docs.unpublished` is a setting of one repository, and it accepts root documents of the site only. The rule holds for each repository, so a setting in each one would be a copy of the same line. The setting still accepts the names, because a project file can hold `AGENTS.md` today.
- **`1lh` for a band.** The unit is the line height of the panel, so each font size gets its own band. `min()` with the token keeps the scan lines of the dark theme at 1 px.

## Rejected alternatives

- **A `base` element in the 404 page.** It changes each link of the page with a fragment also, such as the link to the main part.
- **A new token for the height of a band.** A token cannot know the line height of the text that a panel holds.

## Risks / Trade-offs

- A repository with a domain of its own and no `site_url` gets a 404 page whose links start at the wrong path.
- GitHub can show the list of issue forms when a repository permits no blank issue and has no `bug_report.yml` with a text area. The text of the link is then lost.
