# Spec Delta

## ADDED Requirements

### Requirement: An HTML comment gives no text on a page of the Vue site

`devops docs site build --renderer vue` SHALL emit no text for an HTML comment of a published page, in
a comment block and in an inline comment of a line. The page HTML and the search index SHALL hold no
text of the comment, and the strict build SHALL report no defect for it.

#### Scenario: A page holds a comment block with an empty line and an inline comment

- **WHEN** a page of `docs/` holds `<!-- GENERATED_INDEX_START -->` on its own line, a comment of three
  lines with an empty line and a picture in it, and an inline comment between two words of a line, and
  `build_vue_docs_site()` runs with `strict=True`
- **THEN** the page HTML holds the two words of the line and no text of either comment and no picture
  of the comment, and `search-index.json` holds no text of either comment

### Requirement: A comment inside code stays on the page of the Vue site

The Vue renderer SHALL show a comment that a page holds in a code span or in a code block as the text
of the code.

#### Scenario: Comment syntax in a code span and in a fenced code block

- **WHEN** a page of `docs/` holds `<!-- keep -->` in a code span and in a fenced code block, and
  `build_vue_docs_site()` runs
- **THEN** the page HTML holds `&lt;!-- keep --&gt;` in a `<code>` element of the code span and in the
  `<code>` element of the code block

### Requirement: A raw HTML tag of a page of the Vue site stays text without strict mode

Without `--strict`, the Vue renderer SHALL show each raw HTML tag that is no comment as escaped text,
so no raw HTML of a page becomes an element of the site.

#### Scenario: A script block in a non-strict build

- **WHEN** a page of `docs/` holds a `<script>` block with the text `alert(1)` and
  `build_vue_docs_site()` runs with `strict=False`
- **THEN** the page HTML holds the escaped text of that block and no `<script>` element of that page

### Requirement: The home page of a repository with no home document renders the first page from the site root

When a repository holds no `README.md` and no `index.md`, the Vue site build SHALL write `index.html`
from the first page rendered with the empty page key, so each relative address of that page resolves
from the root of the site.

#### Scenario: The first page links to another page

- **WHEN** a temporary repository holds `docs/guide/a.md`, which links to `b.md`, and `docs/guide/b.md`,
  and `build_vue_docs_site()` runs
- **THEN** the address of that link in `index.html` resolves from the root of the site to the page
  `docs/guide/b/`, and no address of the article leaves the root of the site

#### Scenario: The first page shows a relative picture

- **WHEN** a temporary repository holds `docs/guide/a.md`, which shows `pic.png` as a picture, and the
  picture at `docs/guide/pic.png`, and the build has no address of the repository, and
  `build_vue_docs_site()` runs
- **THEN** the `src` of that picture in `index.html` resolves from the root of the site to
  `docs/guide/pic.png`, and the `src` of the same picture in the page `docs/guide/a/` resolves to that
  same file

## MODIFIED Requirements

### Requirement: The strict Vue site build fails on a raw HTML tag

`devops docs site build --renderer vue --strict` SHALL fail when a published page holds a raw HTML tag,
and the failure SHALL name the page and the line of the tag. The Vue renderer reads raw HTML with the
HTML rules of its parser, emits no text for an HTML comment, and shows each other raw HTML tag as text.

#### Scenario: A div block in a page of docs

- **WHEN** a page of `docs/` holds a `<div>` block and `devops docs site build --renderer vue --strict`
  runs
- **THEN** the command exits non-zero and prints the page path and the line of the `<div>` tag
