# Proposal: #12223

## Why

The Vue docs site gives the heading `Zero-trust security & egress safety principles` the id `zero-trust-security-egress-safety-principles`, but GitHub gives it `zero-trust-security--egress-safety-principles`. Links in the published documents follow GitHub, so a reader who follows one of them on the site opens the top of the page. #12223 reports 12 such links in published pages and 2 more that point to `k8s/README.md`.

## What Changes

- Fix the Vue heading slug rule in `src/devops_cli/docs/vue_pages.py`: remove punctuation first, then replace each whitespace character with one hyphen instead of collapsing a whitespace run to one hyphen. The id for `" & "` becomes two hyphens, as on GitHub.
- Extend the Vue build link pass to check relative links between published pages: `--strict` fails on a link whose anchor is absent from the target page and names the source file and the link. Without `--strict`, the build prints one warning for each such link and still builds the site.
- Add the missing-anchor defect to `SiteDefects` and its messages in `src/devops_cli/lang/en/messages.py`, and document the GitHub heading ids and the strict anchor check in `docs/SDLC.md` and the generated command reference.
- The change has a spec delta because it changes matching of rendering and the behavior of the `--strict` option. The change fits one pull request.
- Tests left out: no test asserts the regex text or another line of a source file, no test reads a sentence of a document, and no test repeats the Zensical renderer check. `docs/TESTING.md` forbids such tests. The document changes are proved by `uv run devops docs check` and the `rumdl` hook.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the Vue site builder gives headings the ids of GitHub, `--strict` rejects a relative link to an absent heading anchor of a published page, and the build of the present published documents passes with `--strict`.

## Impact

- Source: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/docs/site.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`.
- Tests: `tests/docs/test_vue_pages.py`, `tests/commands/test_docs_site.py`; the existing `tests/docs/test_site.py` checks the default of `SiteDefects`.
- Documents: `docs/SDLC.md`, `docs/commands/docs.md` (generated), `docs/CLI_REFERENCE.md` (generated).
- No new dependency, setting, manifest or network request.

## Feasibility

**Premise verdict:** holds.

- `_slugify` in `src/devops_cli/docs/vue_pages.py:244-246` strips `&` with `_SLUG_STRIP_RE` (`[^\w\s-]`), then `_SLUG_SPACE_RE` (`[\s]+`) makes one hyphen of the two spaces that stay. `uv run python -c 'from devops_cli.docs.vue_pages import _slugify; print(_slugify("Zero-trust security & egress safety principles"))'` prints `zero-trust-security-egress-safety-principles`. `_inject_heading_ids` at `src/devops_cli/docs/vue_pages.py:249-266` uses that value for the heading id.
- A scan of the 183 published documents with `MarkdownIt` and `_LinkFinder` at this commit finds 554 fragment links to published pages. With the current slug, 12 are absent from the target page: 5 in `docs/SERVICE_PATTERNS.md`, 4 in `docs/ROADMAP_WORKFLOW.md`, and 1 each in `SECURITY.md`, `docs/guidelines/sre.md` and `docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md`. With one hyphen for each whitespace character, 0 are absent. The two other links of #12223 target `k8s/README.md`, which the Vue site does not publish: `_GitHubLinks.target` at `src/devops_cli/docs/site.py:464-481` rewrites them to GitHub links, so the strict check of published pages does not apply to them.
- The Vue build already has `_LinkFinder` at `src/devops_cli/docs/site.py:501-531`, which returns Markdown link destinations and ignores links in code spans and code blocks. `build_vue_docs_site` uses it only for link rewriting at `src/devops_cli/docs/vue_pages.py:904-911`. The strict checks at `:913-915` and `:934-938` cover raw HTML tags and the built pages, not anchors.
- `_raw_html_tags` finds 0 raw HTML tags in the present published documents. The workflow `.github/workflows/docs-site.yml:110` already runs `uv run devops docs site build --renderer vue --strict`, so this check must pass on the present documents.
- The work is local to the checkout and needs no cluster, metric store or provider account.

## Existing Tool Considered

The alternatives check of #12223 records `github-slugger` (ISC, last activity 2022-12-12) with verdict `partly`: it gives GitHub heading slugs and numeric suffixes, but it gives no internal-link anchor check and is not maintained. This change does not add that dependency. It fixes the existing `_slugify` rule and extends the existing `_LinkFinder` pass of the Vue build. Cost: about 6,000 tokens to build, 2,000 tokens to keep and fix, and about 1 hour elapsed. Internal code deleted: none; `_SLUG_SPACE_RE` changes from a run of whitespace to one whitespace character, and the link pass adds a check that reuses `_LinkFinder`.
