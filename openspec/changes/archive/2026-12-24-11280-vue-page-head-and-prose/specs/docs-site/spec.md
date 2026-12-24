# Spec Delta

## MODIFIED Requirements

### Requirement: The title of a page of the Vue site holds its first heading

The `<title>` of each page that `devops docs site build --renderer vue` builds SHALL be the first heading of the page, a dash and the title of the site. When the first heading is the title of the site, or starts or ends with it as a word, the `<title>` SHALL be the first heading only.

#### Scenario: The title starts with the heading of the page

- **WHEN** `build_vue_docs_site()` runs with the site title `demo` on a page that starts with `# Install guide`
- **THEN** the title is `Install guide — demo`

#### Scenario: The heading already names the site

- **WHEN** `build_vue_docs_site()` runs with the site title `demo` on a page that starts with `# demo`, `# demo — a small tool` or `# Architecture — demo`
- **THEN** the title is the text of that heading

#### Scenario: The heading holds a longer word

- **WHEN** `build_vue_docs_site()` runs with the site title `demo` on a page that starts with `# demonstration`
- **THEN** the title is `demonstration — demo`

## ADDED Requirements

### Requirement: The head of each page of the Vue site describes the site for a shared link

Each page that `devops docs site build --renderer vue` builds SHALL hold `description`, `og:type`, `og:title`, `og:description`, `og:url` and `twitter:card` in its head. The text SHALL come from `site_description` and `site_url` of `zensical.toml`, and each value SHALL be escaped. The head SHALL hold no tag for a setting that is absent, and SHALL hold `og:image` only when `extra.og_image` names an image.

#### Scenario: The settings hold a description and an address

- **WHEN** `zensical.toml` holds `site_description` and `site_url = "https://example.com/demo"`, and the build makes the page of `docs/guide.md`
- **THEN** the head holds the description two times, the `og:url` `https://example.com/demo/docs/guide/` and the card `summary`, and holds no `og:image`

#### Scenario: The settings name an image

- **WHEN** `extra.og_image` holds the URL of an image
- **THEN** the head holds that URL as `og:image` and the card `summary_large_image`

#### Scenario: The repository has no site settings

- **WHEN** the repository holds no `zensical.toml`
- **THEN** the head holds `og:type`, `og:title` and the card `summary`, and no other tag of this requirement

### Requirement: The images of one paragraph of the Vue site stand in a row

The images of one paragraph of a page of the Vue site SHALL stand in a row that continues on the next line when the row is full. An image that is wider than the text SHALL have the width of the text.

#### Scenario: Two badges and a wide image

- **WHEN** Google Chrome opens a page with two badges in one paragraph and an image of 1600 px in another, at 400 px and at 1280 px
- **THEN** the second badge is at the right of the first badge, and the wide image has the width of its paragraph

### Requirement: The Vue site shows a GitHub alert as a callout

`devops docs site build --renderer vue` SHALL show a GitHub alert as a callout whose title is the name of the alert, and SHALL NOT show its marker. The site stylesheet SHALL take the colors and the sizes of the callout from the design tokens.

#### Scenario: A tip and a quotation

- **WHEN** a page holds the alert `> [!TIP]` with a text, and then a quotation
- **THEN** the page holds a callout with the title `Tip` and that text, and holds the quotation as a `blockquote`
