## ADDED Requirements

### Requirement: The Vue site build escapes each rewritten link address
The Vue site build SHALL write the address of each link that it rewrites to a page of the site into the `href` attribute through the `markdown-it` renderer, so that the renderer escapes the attribute, and SHALL NOT add an attribute to the link from the text of the page address.

#### Scenario: A document name with a quote character
- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](docs/x%22%20onclick=%22alert%281%29.md)` and whose published file `docs/x" onclick="alert(1).md` holds a paragraph
- **THEN** the built home page holds one `href` attribute on that link with the escaped page address `docs/x&quot; onclick=&quot;alert(1)/`, and the link has no `onclick` attribute

#### Scenario: A link to another published page keeps its address and its anchor
- **WHEN** `README.md` holds `[x](docs/guide.md#install)` and the site publishes `docs/guide.md`
- **THEN** the built home page holds `href="docs/guide/#install"`

### Requirement: The Vue site build reports a link with an invalid host
When `urlsplit` rejects the host of a link destination, the Vue site build SHALL keep the link as it is, SHALL NOT stop with a `ValueError`, and SHALL record one finding that names the page and the link.

#### Scenario: A malformed IPv6 host in a page of the Vue site
- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)`
- **THEN** the build completes, the built home page keeps `http://[foo:bar]/x.md` as the link address, and `SiteDefects.malformed_links` of the report holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: A malformed host between angle brackets in a page of the Vue site
- **WHEN** the Vue site build runs on a repository whose `README.md` holds the link `<http://[foo:bar]/x.md>`
- **THEN** `SiteDefects.malformed_links` of the report holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: One page names the same malformed link twice
- **WHEN** `README.md` holds the link `[x](http://[foo:bar]/x.md)` in two paragraphs
- **THEN** `SiteDefects.malformed_links` holds one finding for that page and that link

### Requirement: The Zensical stage reports a link with an invalid host
When `urlsplit` rejects the host of a link destination, the Zensical stage SHALL keep the link as it is, SHALL NOT stop with a `ValueError`, and SHALL record one finding that names the page and the link.

#### Scenario: A malformed IPv6 host in a page of the Zensical stage
- **WHEN** `stage_site()` runs on a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)`
- **THEN** the stage completes, the staged `README.md` keeps `http://[foo:bar]/x.md` as the link destination, and `StagedSite.malformed_links` holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: A malformed host between angle brackets in the Zensical stage
- **WHEN** `stage_site()` runs on a repository whose `README.md` holds the link `<http://[foo:bar]/x.md>`
- **THEN** `StagedSite.malformed_links` holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: The site build reports the finding of the stage
- **WHEN** `build_site()` runs on a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)`
- **THEN** `SiteDefects.malformed_links` of the report holds the finding that the stage recorded

### Requirement: Both renderers keep a link with an invalid host unchanged
The Vue build and the Zensical stage SHALL reach the same decision for a link destination whose host `urlsplit` rejects: they SHALL keep the link as it is and SHALL record the same page and the same link.

#### Scenario: The two renderers receive the same malformed link
- **WHEN** a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)` goes through the Vue site build and through `stage_site()`
- **THEN** both keep the link as it is, both record the page `README.md` and the link `http://[foo:bar]/x.md`, and neither raises a `ValueError`
