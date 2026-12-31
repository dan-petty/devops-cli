# Design

## Context

See `proposal.md` for the defect and the numbers of links. The Vue renderer builds heading ids with `_slugify` and `_inject_heading_ids` in `src/devops_cli/docs/vue_pages.py:244-266`. It rewrites links with `_LinkFinder` in `src/devops_cli/docs/site.py:501-531` and `_rewrite_page` in `src/devops_cli/docs/site.py:483-499`, and it collects defects into `SiteDefects` (`src/devops_cli/docs/site.py:133-142`) for `devops docs site build` to print (`src/devops_cli/commands/docs.py:267-282`).

## Goals / Non-Goals

**Goals:**

- The id of a heading in the Vue site is the id that GitHub gives for its text, also when the text contains `&`.
- `devops docs site build --renderer vue --strict` fails when a relative link between published pages names an anchor that the target page does not have, and the error names the source file and the link.
- Without `--strict`, the same build reports each missing anchor as a warning and builds the site, as it does for a raw HTML tag.
- The strict build of the present published documents passes.

**Non-Goals:**

- No change to the Zensical renderer, its `--strict` check or its messages.
- No check of anchors in links that go to GitHub, such as a link to an unpublished repository file. GitHub resolves those anchors.
- No new Markdown parser, slug library or dependency.

## Decisions

### Decision: Replace each whitespace character with one hyphen

`_SLUG_SPACE_RE` in `src/devops_cli/docs/vue_pages.py:65` changes from `re.compile(r"[\s]+")` to `re.compile(r"\s")`. `_SLUG_STRIP_RE` still removes punctuation such as `&`, so `" & "` leaves two spaces and each space becomes one hyphen. `strip("-")` leaves `_slugify` also, because GitHub does not remove a hyphen from the start or the end of an id: `⚠ BREAKING CHANGES` gets `-breaking-changes` and `--strict` gets `--strict`. `_slugify` returns `_SLUG_SPACE_RE.sub("-", clean) or "section"`, and `text.strip()` at its start stays. The duplicate suffix and the fallback `section` stay as they are (`src/devops_cli/docs/vue_pages.py:244-266`).

This follows the GitHub rule that removes punctuation and then maps each space to a hyphen. A special replacement of `" & "` is not used because a heading with another removed punctuation mark between spaces has the same fault.

Proof of the current output: `uv run python -c 'from devops_cli.docs.vue_pages import _slugify; print(_slugify("Zero-trust security & egress safety principles"))'` prints `zero-trust-security-egress-safety-principles`; after the change it prints `zero-trust-security--egress-safety-principles`.

### Decision: Extend the link pass that the Vue build already has

`_inject_heading_ids` returns the set of ids that it writes for a page, including duplicate suffixes. `_render_markdown_pages` keeps those ids on the rendered page (in `_DocPage`), so the check reads the same ids that the built HTML holds.

After the pages render, the build scans each staged Markdown page with the existing `_LinkFinder`. The staged page is after `_rewrite_page`, so links to repository files outside the site are already GitHub URLs and are skipped. For each link destination:

1. Ignore an image, a destination with a scheme or host, an absolute path, and a destination with no fragment.
2. Resolve the path relative to the page's Markdown path with `posixpath.normpath` and `unquote`, as `_rewrite_internal_md_links` does at `src/devops_cli/docs/vue_pages.py:290-312`, and handle the folder form with `index.md` or `README.md`.
3. If the target is not a published page in `md_to_key`, ignore the link.
4. Decode the fragment with `unquote` and check it against the target page's heading ids. When it is absent, record a `MissingAnchor` with the source page, source line and the link destination.

A link with no path uses the same page as the target. A link to a missing local file is no missing heading anchor of a published page and keeps its current behavior.

`MissingAnchor` and `SiteDefects.missing_anchors` live in `src/devops_cli/docs/site.py` beside `RawHtmlTag`. The new field has a default empty list, so `check_built_site` and existing `SiteDefects(...)` equality checks keep their values. In strict mode the build calls a helper that raises `DocsSiteError` with each finding as `page:line link`; the error message and the warning line live in `src/devops_cli/lang/en/messages.py`. Without strict mode, `src/devops_cli/commands/docs.py` prints one warning for each finding, as it does for `raw_html`.

## Rejected alternatives

- **Adopt `github-slugger` for heading ids.** The alternatives check of #12223 records it as `partly` with last activity 2022-12-12: it has no internal-link anchor check and no Vue renderer integration. The fix would still need the `_LinkFinder` check and would add an unmaintained dependency. The local rule is one regex in `src/devops_cli/docs/vue_pages.py:65`.
- **Special-case `&` in `_slugify`.** Replacing `" & "` with `"--"` before `_SLUG_SPACE_RE` fixes the reported heading only. A heading where another punctuation character that `_SLUG_STRIP_RE` removes sits between two spaces has the same defect, so the whitespace rule itself changes.
- **Run the Zensical renderer for the Vue strict check.** The Vue builder writes its own HTML and does not use Zensical (`src/devops_cli/docs/vue_pages.py:870-952`). Starting Zensical would need another build and a process, and its message does not name the source file and link in the Vue page. The existing `_LinkFinder` pass already knows the links of the staged Markdown.
- **Check rendered `href` attributes instead of `_LinkFinder`.** `_LinkFinder` already ignores links in code spans and code blocks and gives the source offset for the line, as the link rewrite uses it (`src/devops_cli/docs/site.py:483-531`). The rendered HTML loses the original link text and would need a reverse mapping from URL keys to Markdown paths.

## Risks / Trade-offs

- A percent-encoded fragment or a duplicate-heading suffix can give a false finding. The check decodes the fragment and uses the same duplicate suffix as `_inject_heading_ids`, so both forms match the rendered id.
- A future broken link in the repository documents fails the strict CI build. The scan at this commit finds 0 absent anchors after the slug change, and the strict build of the copied present documents is a test in the change.
