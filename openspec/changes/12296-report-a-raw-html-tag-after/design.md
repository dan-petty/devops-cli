# Design

## Context

- `_raw_html_tags` (`src/devops_cli/docs/vue_pages.py:1019`) tokenizes each published page with `_markdown(repo_root, raw_html=True)` and hands each token to `_block_raw_html` (`src/devops_cli/docs/vue_pages.py:938`).
- An `inline` token goes to `_inline_raw_html` (`src/devops_cli/docs/vue_pages.py:913`), which reads the `html_inline` children and reports each child that starts with `_TAG_START_RE` (`src/devops_cli/docs/vue_pages.py:71`) at its own source line.
- An `html_block` token goes to `_html_block_tag` (`src/devops_cli/docs/vue_pages.py:931`), which strips the first line of `token.content` and returns it only when that line starts with `_TAG_START_RE`. `_block_raw_html` reports one finding for the token at `token.map[0] + 1`.
- `markdown-it-py` 4.3.0 reads a line that starts with `<!--` as one `html_block` token, and it reads that same line after a word as an `inline` token. Proof, with the options of `_MARKDOWN_OPTIONS` (`src/devops_cli/docs/vue_pages.py:125`) and `html: True`:
  - `<!-- note --> <b>bold</b>\n` gives `html_block [0, 1] '<!-- note --> <b>bold</b>\n'`.
  - `text <!-- note --> <b>bold</b>\n` gives `inline [0, 1]` with the children `text`, `html_inline`, `text`, `html_inline`, `text`, `html_inline`.
  - The renderer sets `html: False`, so the HTML block becomes the paragraph `<p>&lt;!-- note --&gt; &lt;b&gt;bold&lt;/b&gt;</p>` and the reader sees the tag as text.
- A probe run of `_raw_html_tags` on `docs/guide.md` with the line `<!-- note --> <b>bold</b>` at line 3 returned `[]`.

## Goals / Non-Goals

**Goals:**

- Report a raw HTML tag that follows an HTML comment in an HTML block, at the line of the tag, with the text of the tag.
- Keep the findings of the pages of this checkout unchanged: 10 `html_block` tokens start no tag in the published documents, and all 10 hold only comments.

**Non-Goals:**

- Change the number of findings of an HTML block from one to one per tag. That change moves the counts of existing warnings and of `tests/docs/test_vue_pages.py:757`, and it belongs to an item of its own.
- Change the inline path, the renderer, the message `site_raw_html` (`src/devops_cli/lang/en/messages.py:1520`) or a document.
- Change HTML comments in the rendered page. That work is PR #12270, which is open.

## Decisions

### Decision: strip the HTML comments of the block content, then report its first raw HTML tag

`_html_block_tag` returns the zero-based line offset and the text of the first raw HTML tag of the token, and `_block_raw_html` reports the line `token.map[0] + 1 + offset`.

1. Remove each HTML comment of `token.content` with `re.compile(r"<!--.*?-->", re.DOTALL)`. Each newline of a removed comment becomes one newline, so the line numbering of the rest of the content stays.
2. Search the remaining text for the first raw HTML tag with `re.compile(r"</?[A-Za-z][^>]*>")`. That is the tag shape of `_TAG_START_RE` with the end of the tag, so `</` and a name come first, and a comma-separated value such as the text of a `<div class="a">` stays whole.
3. Return `(text.count("\n", 0, match.start()), match.group(0))`, or `(0, "")` for no match.

The proof of the shape of the two cases that decide this design is the tokenizer run of "Context":

- `<!-- note --> <b>bold</b>`: the comment is removed, `<b>` is the first tag, the offset is 0, and the finding reads `("docs/guide.md", 1, "<b>")`.
- `<!-- note -->` alone: no tag stays, so the token gives no finding.
- `<!--\nnote\n--> <b>bold</b>` reads as one `html_block [0, 3]` token, so the comment is removed over two lines, `<b>` is at the third line, and the finding has line 3.
- `<div class="a">\ncard\n</div>`: no comment, the first tag is `<div class="a">` at offset 0, and the finding keeps line 1 and the tag text `<div class="a">`, as `_html_block_tag` gives it now.

### Decision: the tag text of a finding is the tag, not its line

The warning `site_raw_html` (`src/devops_cli/lang/en/messages.py:1520`) reads "holds the raw HTML tag {tag} at line {line}", so a finding for `<!-- note --> <b>bold</b>` reads "holds the raw HTML tag <b>bold</b>" when the line text goes into the message, and "holds the raw HTML tag <b>" when the tag goes into it. The second form names what the reader must change and matches the tag text that the inline path reports for `<b>bold</b>` with no comment (`tests/docs/test_vue_pages.py:844`).

### Decision: a document change is out of scope

`docs/commands/docs.md` and `docs/SDLC.md` state the rule already: a page of `docs/` holds no raw HTML tag that the Vue renderer shows as text, and `--renderer vue --strict` fails on one and names the page and the line (`openspec/specs/docs-site/spec.md:279`). The change makes the code obey that rule. The strict build of this checkout stays clean after the change, because the 10 `html_block` tokens that start no tag hold only comments (census in the proposal).

## Rejected alternatives

- **Use `_strip_html_comments` of PR #12270.** PR #12270 is open and holds no merge, so this change adds no reference to a helper that main does not hold; the change also strips the content for its own token, which the helper of the rendered-page path does not do.
- **Strip only a leading comment of the first line.** A line-wise `re.sub(r"^<!--.*?-->", "", first_line)` reports `<!-- note --> <b>bold</b>` but misses `<!--\nnote\n--> <b>bold</b>`, which the tokenizer reads as one `html_block [0, 3]` token with the tag on the third line. Evidence: the tokenizer run of "Context". The comment removal over the whole content covers both with one line of code.
- **Report every tag of the block.** It changes the count of `tests/docs/test_vue_pages.py:757` from 2 to 4 findings for two `<div>` blocks, and it changes the warnings of every block that holds a nested tag. The item asks for the tag that follows a comment, so the change keeps one finding for each block, as `_block_raw_html` gives it now.
- **Keep the whole first line as the tag text.** The message would read "holds the raw HTML tag <b>bold</b>", and the same line with a word before the comment reports the tag `<b>` (`tests/docs/test_vue_pages.py:844`). The tag text is the tag.

## Risks / Trade-offs

- The tag pattern `</?[A-Za-z][^>]*>` takes text up to the first `>`, so a tag with a `>` in a quoted value is cut at that `>` and the message names the part. The block path never read past the first line before, and the finding still names the page and the line, which is what the check must do.
- A block of a declaration or a CDATA section that holds a tag now gives a finding, because the whole content is read instead of the first line. Such a block is shown as text by the renderer too, so a finding is correct. No document of this checkout holds one (census in the proposal).
