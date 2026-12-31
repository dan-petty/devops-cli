# Proposal

## Why

The strict Vue docs build must report each raw HTML tag that the site shows as text (#12296). It does not report a tag that follows an HTML comment on the same line, so a page such as `<!-- note --> <b>bold</b>` shows the tag as text and the strict build passes. No document of this repository holds such a line today, so no page is wrong now, but the check gives a false pass to the next page that has one.

## What Changes

- The raw HTML check of the Vue site build reads the text of an HTML block token outside its HTML comments, and it reports the first raw HTML tag of that text at the line of the tag. A tag that follows a comment on the same line now gives a finding.
- A block that holds only an HTML comment keeps giving no finding.
- Tests in `tests/docs/test_vue_pages.py` compare the findings of eight blocks: a tag after a comment of one or two lines, only a comment, a tag in a comment, a comment in an attribute, a tag with no `>`, a code span and an autolink.
- No document changes: `docs/commands/docs.md` and `docs/SDLC.md` state the rule already, and the change makes the code obey it. No message and no command option changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: one ADDED requirement states that the raw HTML check reports a tag that follows an HTML comment and gives no finding for a comment alone.

## Impact

- `src/devops_cli/docs/vue_pages.py`: `_html_block_tag` and `_block_raw_html`, the check of `devops docs site build --renderer vue` and its `--strict` mode.
- No dependency, manifest, workflow or message change.

## Feasibility

The premise was confirmed against the installed `markdown-it-py` 4.3.0 and against the check of this checkout at `0afa261a46`.

- `markdown-it-py` 4.3.0 reads `<!-- note --> <b>bold</b>` as one `html_block` token with the map `[0, 1]` and the content `'<!-- note --> <b>bold</b>\n'`, and it reads `text <!-- note --> <b>bold</b>` as an `inline` token. Command: `uv run python -c` on `MarkdownIt("gfm-like", {"linkify": False, "typographer": False, "alerts": True, "html": True}).parse`, as `_markdown` builds it.
- With `html: False` the renderer of the site turns that line into `<p>&lt;!-- note --&gt; &lt;b&gt;bold&lt;/b&gt;</p>`, so the reader sees the tag as text.
- `_html_block_tag` (`src/devops_cli/docs/vue_pages.py:931`) reads only the first line of the token and returns a tag only when that line starts with `_TAG_START_RE` (`^</?[A-Za-z]` at `src/devops_cli/docs/vue_pages.py:71`). The line starts with `<!--`, so it returns `""`.
- A probe run of `_raw_html_tags` on a document with the line `<!-- note --> <b>bold</b>` at line 3 of `docs/guide.md` returned `[]`.
- Census of the published documents of this checkout: `_discover_markdown_files` names 184 documents, and the tokenizer reads 10 `html_block` tokens whose first line starts no tag. All 10 hold only an HTML comment and no tag outside the comment: the markers `QUALITY_LIMITS_START` and `QUALITY_LIMITS_END` of `CONTRIBUTING.md`, `ADR_INDEX_START` and `ADR_INDEX_END` of `docs/adr/README.md`, `GENERATED_INDEX_START` and `GENERATED_INDEX_END` of `docs/index.md`, and `JOB_RESULTS_START`, `JOB_RESULTS_END`, `JOB_GRADES_START` and `JOB_GRADES_END` of `docs/roadmap/job-success.md`. So the strict build stays clean on this checkout, and no follow-up issue is necessary for the current tree.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of the item (2026-12-31, verdict `none`) found no external tool. The need is one defect of the project's own `markdown-it` token walk: the strict build already runs that library and no linter reports the tokens of this site. The change adds no library, no checker and no new code to keep. Cost written as AGENTS.md asks: an external checker over the 184 published documents would take more than 5,000 tokens of setup to keep a second parser aligned with `_markdown` of the site, and it would still need the picture pair of rule D3 and the alert rule of `_MARKDOWN_OPTIONS`; the fix of two functions of `src/devops_cli/docs/vue_pages.py` is one small edit.

Internal code the change deletes: the first-line rule of `_html_block_tag` (`src/devops_cli/docs/vue_pages.py:931`), which reads no comment. No other code is deleted.

The change fits one pull request.

## Open Questions

- The check reports one finding for each HTML block token while the requirement "The Vue site build warns on a raw HTML tag without strict mode" of `docs-site` says one warning for each raw HTML tag. A block such as `<div class="a">\ncard\n</div>` gives one finding on line 1 and no finding for `</div>` on line 3. The change keeps that count, so the change stays small and the existing warnings of the site stay the same. A separate item can align the count of a block with the count of its tags.
