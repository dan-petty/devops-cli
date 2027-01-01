# Design

## Context

See `proposal.md` - Why. The Vue docs site build derives each heading id in `_inject_heading_ids` of `src/devops_cli/docs/vue_pages.py:348` from the heading HTML with the tags removed. The strict build checks each relative link to a published page in `_missing_anchor` of `src/devops_cli/docs/vue_pages.py:1225`, from the raw destination bytes that `_LinkFinder.destinations` of `src/devops_cli/docs/site.py:582` returns. Each link that names a published page gets its address in `_address_links` of `src/devops_cli/docs/vue_pages.py:392`, which writes into the `link_open` token before the renderer renders it.

The probes of the plan (see `proposal.md` - Feasibility) give the current values: `_slugify("⚙️ Installation")` is `-installation`, `_slugify("हिन्दी")` is `हनद`, `_slugify("Lib ")` is `lib`, and the strict build exits 1 for the three link cases and writes `href="../../docs/c#/"` for the fourth.

## Goals / Non-Goals

**Goals:**

- The id of a heading is the id that `github-slugger` 2.0.0 gives the same text.
- The anchor check reads the anchor of the address that the Markdown parser gives the link.
- The path of each internal link that the build rewrites is percent-encoded.

**Non-Goals:**

- The navigation links, the search index and the file names on disk of a page under a folder that holds `#`. The issue names only the internal links of the pages; see Open Questions.
- The Zensical stage of `src/devops_cli/docs/site.py`.
- The fallback id `section` of `_slugify` (`src/devops_cli/docs/vue_pages.py:345`) stays as it is.

## Decisions

### The heading id uses the Unicode categories of the standard library

`_slugify(text)` lower-cases the text, drops each character whose `unicodedata.category()` is `No`, `Pd` (but not `-`), `Pe`, `Pf`, `Pi`, `Po`, `Ps`, `S` followed by any letter, `Cc`, `Cf`, `Cn`, `Co` or `Z` other than the space, and replaces each space with `-`. It returns `section` when no character is left.

Proof that this reproduces GitHub: the script of the plan gives `zero-trust-security--egress-safety-principles`, `response--remediation-sla`, `port-forwarding--automated-configuration`, `-breaking-changes` and `--strict` for the five texts of `_GITHUB_HEADING_IDS` (`tests/docs/test_vue_pages.py:49`), `\ufe0f-installation` for `⚙️ Installation` and `हिन्दी` for `हिन्दी`. `unicodedata.category("\ufe0f")` is `Mn`, and `re.compile(r"[^\w\s-]")` of `src/devops_cli/docs/vue_pages.py:75` removes it, because the `\w` of Python holds no combining mark.

### The title of the page keeps its trim

`_inject_heading_ids` strips the plain text of a heading twice: the `.strip()` of `plain` at `src/devops_cli/docs/vue_pages.py:357` and the `text.strip()` of `_slugify` at `src/devops_cli/docs/vue_pages.py:344`. The Markdown parser already removes a space at the end of the heading line, so `## Lib ` reaches the function as `Lib` and keeps the id `lib`. A space before an image stays in the HTML and reaches the function as `Lib `, which GitHub slugs as `lib-`. The id therefore takes the plain text without a trim, and the first level-1 heading, which is the title of the page, keeps the trim.

### The anchor check compares the address that the parser gives the link

`_LinkFinder` (`src/devops_cli/docs/site.py:567`) gives the byte span of each destination so that the finding names the page, the line and the link as the source holds them. The destination text itself carries the Markdown escapes, so `guide.md#my\_heading` names the anchor `my_heading` only after the parser reads it. The check keeps the finder for the finding, and when the raw destination names no anchor that the target page has, parses the destination as one inline link with the parser of `_markdown(repo_root)` and compares the anchor of the address that it gives. A destination that gives no link falls back to the raw destination, so the check never holds back a finding.

Proof: the parser reads `[i](guide.md#my\_heading)` as the address `guide.md#my_heading`, and leaves `#%EF%B8%8F-installation` and `c%23/` as written.

### The rewritten path is percent-encoded with `quote`

`_address_links` sets the href to `quote(rel)` plus the fragment as the source writes it, as `_address_images` does at `src/devops_cli/docs/vue_pages.py:432`. `quote` keeps `/` and encodes `#` as `%23`, a space as `%20`, `=` as `%3D` and each non-ASCII character as its UTF-8 `%XX` form. The fragment stays unencoded, so `#%EF%B8%8F-installation` stays as it is. The decoded path comes from `_link_target_md`, which unquotes the destination (`src/devops_cli/docs/vue_pages.py:1217`), so no path is encoded twice.

The existing expectation of `tests/docs/test_vue_pages.py:1245` and `:1248` changes to `docs/x%22%20onclick%3D%22alert%281%29/`, and the scenario "A document name with a quote character" of `docs-site` states the new address.

## Rejected alternatives

- **Call the npm package `github-slugger` 2.0.0 from the build.** The build runs in Python, so it needs a Node process for each heading, or one Node process for all headings of a build, which `src/devops_cli/docs/vue_pages.py` never starts: the only subprocess calls of the module are `git show` and `git remote get-url origin` (`_GIT_SHOW` and `_GIT_ORIGIN`, `src/devops_cli/docs/vue_pages.py:89`). The rule is about 25 lines of Python with `unicodedata.category`.
- **Add the Python package `github-slugger`.** Its last release is 2022-12-12 (the alternatives block of #12299, `https://deps.dev/pypi/github-slugger`), it takes plain text rather than a Markdown heading, and it gives no anchor check and no percent-encoding.
- **Use `pymdown-extensions`, which the `docs` dependency group already holds.** Its slug function removes combining marks and trims the text (the issue text of #12299), so the variation selector and the terminal image stay wrong; it is also outside the dependency groups of the runtime.
- **Decode the Markdown escapes of the destination with a regular expression over the escapable punctuation of CommonMark.** It repeats the escape rules of the parser in a second place, and the parser of the site already reads the destination exactly as the page of GitHub does.
- **Compare the tokens of the whole page with the tokens of the check.** A line holds several links, so a token gives no line and no raw link text for the finding that the requirement "The missing-anchor warning names the page and the link as they stand" asks for.
- **Encode the address with `quote_plus` or `urlencode`.** `quote_plus` writes a space as `+` and `urlencode` encodes `/`, which breaks each relative path.

## Risks / Trade-offs

- A link destination that the parser does not read as a link falls back to the raw comparison, so a link that is no link of the parser keeps the finding that the raw text gives. The risk is a wrong warning rather than a missing one.
- The path of the folder `docs/c#/` on disk still holds `#` and the built file is `docs/c#/index.html`. The server of GitHub Pages decodes `%23` in a request to `#`, so the encoded href reaches that file. That is an expectation, not a read; no test of this repository can show it.

## Open Questions

- The navigation link of a page under a folder that holds `#` and the `href` of the search index entry still hold the raw path: `_render_nav_html` (`src/devops_cli/docs/vue_pages.py:558`) writes `html.escape(f"{root_prefix}{target}")` and the search entry writes `page.url_key` (`src/devops_cli/docs/vue_pages.py:883`). The issue names only the internal links of the pages. A follow-up issue decides whether these addresses are percent-encoded too.
