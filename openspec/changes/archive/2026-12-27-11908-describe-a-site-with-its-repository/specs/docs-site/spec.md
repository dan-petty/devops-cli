## MODIFIED Requirements

### Requirement: The head of each page of the Vue site describes the site for a shared link

Each page that `devops docs site build --renderer vue` builds SHALL hold `description`, `og:type`, `og:title`, `og:description`, `og:url` and `twitter:card` in its head. The text SHALL come from `site_url` and `site_description` of `zensical.toml`, or from the event of GitHub Actions for an absent description, and each value SHALL be escaped. The head SHALL hold no tag for a value that is absent, and SHALL hold `og:image` only when `extra.og_image` names an image.

#### Scenario: The settings hold a description and an address

- **WHEN** `zensical.toml` holds `site_description` and `site_url = "https://example.com/demo"`, and the build makes the page of `docs/guide.md`
- **THEN** the head holds the description two times, the `og:url` `https://example.com/demo/docs/guide/` and the card `summary`, and holds no `og:image`

#### Scenario: The settings name an image

- **WHEN** `extra.og_image` holds the URL of an image
- **THEN** the head holds that URL as `og:image` and the card `summary_large_image`

#### Scenario: The repository has no site settings

- **WHEN** the repository holds no `zensical.toml`, and `GITHUB_EVENT_PATH` is not set
- **THEN** the head holds `og:type`, `og:title` and the card `summary`, and no other tag of this requirement

## ADDED Requirements

### Requirement: The Vue site takes an absent description from the event of GitHub Actions

When `zensical.toml` holds no `site_description`, the description of each page of the Vue site SHALL be `repository.description` of the JSON file that `GITHUB_EVENT_PATH` names.

#### Scenario: GitHub Actions gives the description of the repository

- **WHEN** the settings hold no `site_description`, and the file of `GITHUB_EVENT_PATH` holds a `repository.description`
- **THEN** the head holds that text as `description` and `og:description`

#### Scenario: The settings hold a description

- **WHEN** the settings hold a `site_description`, and the event file holds another text
- **THEN** the head holds the text of the settings

#### Scenario: The event holds no description

- **WHEN** the settings hold no `site_description`, and the event file holds a null description or no repository
- **THEN** the build passes and the head holds no description tag
