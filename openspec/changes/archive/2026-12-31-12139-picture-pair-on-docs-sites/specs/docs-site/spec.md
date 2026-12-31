## ADDED Requirements

### Requirement: The Vue site shows a picture pair in the theme of the page

The Vue renderer SHALL read the `<picture>` block of rule D3 of `docs/DESIGN.md` in one form: a block of four lines before an empty line or the page end, with a dark source and an image with `src`, `width`, `height` and `alt`. Each path SHALL be a relative path of a PNG, WebP, AVIF or JPEG file in `docs/`, not in `docs/agent/`. The site SHALL hold both files, and the page SHALL show the picture of its theme with no script. Another form SHALL stay raw HTML. No raw HTML SHALL go to the site.

#### Scenario: A home page and a page of docs hold the block

- **WHEN** `build_vue_docs_site()` runs with `strict` on a repository whose `README.md` and `docs/guide/page.md` hold the block with the two files of `docs/assets/`
- **THEN** the build passes, each page holds two images whose addresses start at the page, the site holds the two files, and the text of `alt` is escaped

#### Scenario: A block of another form

- **WHEN** a block has one more attribute or tag, no `alt` text, an address of another host, a root path, a path out of `docs/`, a path in `docs/agent/`, or a file that is absent or no image
- **THEN** the build with `strict` stops and names the page and the line, and the build without `strict` shows the block as text and copies no file

#### Scenario: The reader changes the theme

- **WHEN** Google Chrome opens the page in the light or the dark color scheme, and the reader selects the other theme and then `System` with the theme switch
- **THEN** the page shows the picture of the color scheme, then the picture of the other theme, and then the first one, and the browser loads the second picture only after the first change

### Requirement: The link preview of the Vue site shows a picture

The head of each page of the Vue site SHALL hold the absolute address of one image as `og:image` when the site has one. The image SHALL be `extra.og_image` of `zensical.toml`, or the light picture of the first picture pair of the home page, with its text as `og:image:alt`. A site with neither SHALL have no `og:image`.

#### Scenario: The home page holds a picture pair

- **WHEN** `README.md` and `docs/guide.md` each hold a picture pair, and `extra.og_image` is absent
- **THEN** the head of the two pages holds the absolute address of the light picture of `README.md` as `og:image`, its text as `og:image:alt` and the card `summary_large_image`

#### Scenario: The settings name another image

- **WHEN** `README.md` holds a picture pair and `extra.og_image` is `https://example.com/a.png`
- **THEN** the head of each page holds `https://example.com/a.png` as `og:image` and no `og:image:alt`

## MODIFIED Requirements

### Requirement: The strict Vue site build fails on a raw HTML tag

`devops docs site build --renderer vue --strict` SHALL fail when a published page holds a raw HTML tag, and the failure SHALL name the page and the line of the tag. The Vue renderer sets `html: False` and shows each raw HTML tag as text. A picture pair in the form of rule D3 of `docs/DESIGN.md` is no raw HTML tag.

#### Scenario: A div block in a page of docs

- **WHEN** a page of `docs/` holds a `<div>` block and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and prints the page path and the line of the `<div>` tag

### Requirement: The site-build docs state the rule for raw HTML tags

`docs/commands/docs.md` and `docs/SDLC.md` SHALL state that a page of `docs/` holds no raw HTML tag that the Vue renderer shows as text, that the picture pair of rule D3 is no such tag, and that `--renderer vue --strict` fails on one and names the page and the line.

#### Scenario: The site-build docs show the rule

- **WHEN** a reader reads the `--strict` row of `docs/commands/docs.md` and the docs site build section of `docs/SDLC.md`
- **THEN** both state that a page of `docs/` holds no raw HTML tag but the picture pair, and that `--renderer vue --strict` fails on one and names the page and the line

### Requirement: The head of each page of the Vue site describes the site for a shared link

Each page that `devops docs site build --renderer vue` builds SHALL hold `description`, `og:type`, `og:title`, `og:description`, `og:url` and `twitter:card` in its head. The text SHALL come from `site_url` and `site_description` of `zensical.toml`. For an absent description it SHALL come from the event of GitHub Actions, and for an absent address from GitHub Pages. Each value SHALL be escaped, and the head SHALL hold no tag for a value that is absent.

#### Scenario: The settings hold a description and an address

- **WHEN** `zensical.toml` holds `site_description` and `site_url = "https://example.com/demo"`, and the build makes the page of `docs/guide.md`
- **THEN** the head holds the description two times, the `og:url` `https://example.com/demo/docs/guide/` and the card `summary`, and holds no `og:image`

#### Scenario: The settings name an image

- **WHEN** `extra.og_image` holds the URL of an image
- **THEN** the head holds that URL as `og:image` and the card `summary_large_image`

#### Scenario: The repository has no site settings

- **WHEN** a repository with the origin `https://github.com/example/demo.git` holds no `zensical.toml`, and `GITHUB_EVENT_PATH` is not set
- **THEN** the head holds `og:type`, `og:title`, the `og:url` `https://example.github.io/demo/` and the card `summary`, and no other tag of this requirement
