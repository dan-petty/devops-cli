## ADDED Requirements

### Requirement: The Vue site shows no text of YAML front matter

`devops docs site build --renderer vue` SHALL emit no text, no heading and no horizontal line for a
YAML front matter block at the start of a published page, so the page starts with the title of the
document. The page HTML and `search-index.json` SHALL hold no key and no value of the front matter.
The site SHALL keep a horizontal line that a document with no front matter holds between two
paragraphs.

#### Scenario: A page of a document with front matter

- **WHEN** a published page holds a front matter block of three lines, an empty line and a level-1
  title, and `build_vue_docs_site()` runs
- **THEN** the article HTML of the page opens with the `<h1>` element of that title and holds no
  `<hr` element and no heading above it

#### Scenario: A search entry of a document with front matter

- **WHEN** a published page holds a front matter block with the key `status` and the value
  `superseded` above a body word, and `build_vue_docs_site()` runs
- **THEN** the excerpt of that page in `search-index.json` holds the body word and holds neither
  `status` nor `superseded`

#### Scenario: A horizontal line of a document with no front matter

- **WHEN** a published page with no front matter holds two paragraphs with `---` between them, and
  `build_vue_docs_site()` runs
- **THEN** the article HTML of the page holds an `<hr` element between the two paragraphs

### Requirement: The raw HTML check reads no tag of the front matter and keeps each source line

The raw HTML check of the Vue site build SHALL report no finding for a raw HTML tag that a YAML front
matter block holds, and SHALL report a raw HTML tag after the front matter at its line in the source
file.

#### Scenario: A raw HTML tag before and after the front matter

- **WHEN** a published page holds a front matter block of lines 1 to 3 with a `<b>` tag in a value,
  an empty line 4 and a `<b>` tag on line 5, and `build_vue_docs_site()` runs
- **THEN** the defects of the build hold two raw HTML findings for that page, at line 5 with the tags
  `<b>` and `</b>`, and no finding of line 2
