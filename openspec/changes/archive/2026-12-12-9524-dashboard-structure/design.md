# Design

## Decisions
- **Warnings, not errors.** The environment repositories pin a release of the linter. An error would fail their checks on the first release. Each repository removes its warnings in its own issue (dan-petty/homelab#1340, dan-petty/danielpetty.com#265).
- **One link by tag.** A `dashboards` link with `tags: [<repo>]` lists each dashboard with that tag, so a new dashboard of the folder shows in all others with no edit. The link keeps the time range and the variables, as the hand-written links did.
- **The repository is the first tag.** The linter cannot know the name of the repository, so it checks that a tag exists and that the link has tags. The template and the DESIGN row name the order.
- **Refresh limit.** 60 seconds. An unparsable refresh is not reported.

## Rejected alternatives
- An error severity: breaks the checks of two repositories on the first release.
- A link for each sibling, written by the template: needs the list of the siblings in each spec, and it goes out of date when a dashboard is added.
