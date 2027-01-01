# Spec Delta

## MODIFIED Requirements

### Requirement: Vue heading ids match GitHub

The Vue docs site builder SHALL give each heading the id of `github-slugger` 2.0.0: lower case, then remove each character of the Unicode categories `No`, `Pd` except `-`, `Pe`, `Pf`, `Pi`, `Po`, `Ps`, `S*`, `Cc`, `Cf`, `Cn`, `Co` and `Z*` except the space, then replace each space with one hyphen. It SHALL keep each combining mark and `_`, trim no text, give `section` to a heading with no character left, and each id SHALL equal the id in the GitHub id table of the test.

#### Scenario: Heading with an ampersand

- **WHEN** the Vue renderer builds a page with the heading `Zero-trust security & egress safety principles`
- **THEN** the heading id is `zero-trust-security--egress-safety-principles`

#### Scenario: Heading that starts with a hyphen

- **WHEN** the Vue renderer builds a page with the heading `--strict`
- **THEN** the heading id is `--strict`

#### Scenario: Heading with an emoji and a variation selector

- **WHEN** the strict Vue build runs on a repository whose `README.md` holds the heading `## ⚙️ Installation` and the link `[i](#%EF%B8%8F-installation)`
- **THEN** the build exits 0, the heading id is `\ufe0f-installation`, and the accepted link holds the same fragment

#### Scenario: Heading that ends with an image

- **WHEN** the strict Vue build runs on a repository whose `README.md` holds the heading `## Lib ![b](https://example.com/b.svg)` and the link `[i](#lib-)`, and a second page holds the heading `## Lib`
- **THEN** the build exits 0, the first heading id is `lib-`, and the id of the heading `## Lib` is `lib`

#### Scenario: Heading in Devanagari

- **WHEN** the Vue renderer builds a page with the heading `## हिन्दी`
- **THEN** the heading id is `हिन्दी`, and it holds the same combining marks as the heading text

### Requirement: Strict Vue build rejects an absent heading anchor

`devops docs site build --renderer vue --strict` SHALL fail when a relative link to a published page names an anchor that the target page does not have, and the failure SHALL name the source file and the link. Without `--strict`, the build SHALL print one warning for each such link and build the site. The check SHALL compare the anchor of the address that the Markdown parser gives the link.

#### Scenario: Missing heading anchor with strict

- **WHEN** a published document links to a heading anchor that the target published page does not have and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and its output names the source file and the link

#### Scenario: Missing heading anchor without strict

- **WHEN** a published document links to a heading anchor that the target published page does not have and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0, prints a warning that names the source file and the link, and builds the site

#### Scenario: Escaped underscore in a heading link

- **WHEN** the strict Vue build runs on a repository whose published page `docs/start.md` holds `[i](guide.md#my\_heading)` and whose published page `docs/guide.md` holds the heading `## My_heading`
- **THEN** the build exits 0 and reports no missing heading anchor

### Requirement: The Vue site build escapes each rewritten link address

The Vue site build SHALL write the address of each link that it rewrites to a page of the site into the `href` attribute through the `markdown-it` renderer, so that the renderer escapes the attribute, and SHALL NOT add an attribute to the link from the text of the page address. The path SHALL be a percent-encoded URL path, keeping `/`, and the fragment SHALL stay as the source writes it.

#### Scenario: A document name with a quote character

- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](docs/x%22%20onclick=%22alert%281%29.md)` and whose published file `docs/x" onclick="alert(1).md` holds a paragraph
- **THEN** the built home page holds one `href` attribute on that link with the escaped page address `docs/x%22%20onclick%3D%22alert%281%29/`, and the link has no `onclick` attribute

#### Scenario: A link to another published page keeps its address and its anchor

- **WHEN** `README.md` holds `[x](docs/guide.md#install)` and the site publishes `docs/guide.md`
- **THEN** the built home page holds `href="docs/guide/#install"`

#### Scenario: A link to a published folder that holds a hash

- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](docs/c%23/)` and whose published page `docs/c#/README.md` holds a paragraph
- **THEN** the built home page holds `href="docs/c%23/"`

#### Scenario: A link to a file under a published folder that holds a hash

- **WHEN** the Vue site build runs on a repository whose published page `docs/start.md` holds `[y](c%23/README.md)` and whose published page `docs/c#/README.md` holds a paragraph
- **THEN** the built page of `docs/start.md` holds `href="../../docs/c%23/"`
