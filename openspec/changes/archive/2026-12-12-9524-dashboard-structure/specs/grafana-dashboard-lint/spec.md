## ADDED Requirements

### Requirement: Folder structure rule
For non-upstream dashboards, the dashboard linter SHALL report a warning for each of these: a `refresh` faster than 1 minute, a `timezone` other than `utc`, an empty `description`, no `tags`, no link of the type `dashboards` that has `tags`, and a link of the type `link` whose `url` starts with `/d/`. It SHALL report nothing for an upstream copy.

#### Scenario: A dashboard with the structure has no finding
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard with a description, tags, the timezone `utc`, the refresh `1m` and one `dashboards` link with tags
- **THEN** it returns no dashboard-level warning

#### Scenario: A dashboard that breaks the structure warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard with the refresh `10s`, the timezone `browser`, no description, no tags and no link
- **THEN** it returns one warning for each of the five parts

#### Scenario: A link to one dashboard warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard that has a link of the type `link` with the url `/d/pipeline`
- **THEN** it returns a warning that names the title of the link
