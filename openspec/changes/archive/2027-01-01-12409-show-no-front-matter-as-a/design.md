# Design

## Context

See `proposal.md` - Why. `_markdown` (`src/devops_cli/docs/vue_pages.py:1041`) builds one
`MarkdownIt("gfm-like", {... "html": True})` with the picture-pair block rule before `html_block`
and three render rules. Three readers use that same parser:

- the page render and the search excerpt, through `_render_page_article`
  (`src/devops_cli/docs/vue_pages.py:1133`), where the excerpt is the text of the rendered body HTML
  (`src/devops_cli/docs/vue_pages.py:1178`);
- the raw HTML check, `_raw_html_tags` (`src/devops_cli/docs/vue_pages.py:1078`), where the line of a
  finding comes from `token.map[0] + 1` (`src/devops_cli/docs/vue_pages.py:999` and
  `src/devops_cli/docs/vue_pages.py:1001`);
- the missing-anchor check, `_missing_anchors` (`src/devops_cli/docs/vue_pages.py:1291`) with
  `_parsed_destination` (`src/devops_cli/docs/vue_pages.py:1241`), whose line comes from the byte
  offset of the link in the source (`src/devops_cli/docs/vue_pages.py:1288`).

Because one parser serves all three, a rule that changes the number of source lines before a token
moves the line that the checks report.

## Goals / Non-Goals

**Goals:**

- Each of the three readers treats a front matter block as metadata and gives it no text and no
  finding, and each keeps the source line numbers of the document that follows.
- One parser, one behaviour: the page, the search index and the raw HTML check agree.

**Non-Goals:**

- No change to the anchor, link or picture rules, and no change to the front matter of a document.
- No change to `src/devops_cli/docs/adr_path_history.py`, which already parses front matter of the
  same records.

## Decisions

### Add `front_matter_plugin` to `_markdown`

`_markdown` calls `.use(front_matter_plugin)` of `mdit_py_plugins.front_matter`. The plugin inserts
one block rule that reads a block between `---` and `---` at the start of the document as a token of
type `front_matter`, with `map` covering the block, and registers a render rule that writes the empty
string.

The proof that the plugin gives the wanted token on the real document, with `markdown-it-py` 4.3.0
and `mdit-py-plugins` 0.7.0 (`uv.lock:2250`):

```text
$ uv run --no-sync python -c "import pathlib;from mdit_py_plugins.front_matter import front_matter_plugin;from devops_cli.docs import vue_pages as v;t=pathlib.Path('docs/adr/0001-github-is-the-roadmap-source.md').read_text();p=v._markdown(pathlib.Path('.').resolve()).use(front_matter_plugin);print(repr(p.render(t)[:60]));print([(x.type,x.map) for x in p.parse(t,{})][:3])"
"\n<h1>GitHub is the roadmap's source of truth</h1>\n<p>The roa"
[('front_matter', [0, 8]), ('heading_open', [9, 10]), ('inline', [9, 10])]
```

The heading token keeps `map [9, 10]`, the line it holds in the source file, so no finding moves.
Without the plugin the same text starts `<hr />\n<h2>status: superseded...`, which is the fault.

The render rule of the plugin writes nothing, so `_markdown` needs no render rule for the token, and
`_block_raw_html` needs no change: it returns a finding only for a token of type `html_block` or
`inline` (`src/devops_cli/docs/vue_pages.py:993`), so a tag inside the front matter gives none. The
proof for a source whose front matter is lines 1 to 3 and whose body holds `<b>` on line 5:

```text
$ uv run --no-sync python -c 'from mdit_py_plugins.front_matter import front_matter_plugin;from devops_cli.docs import vue_pages as v;import pathlib;r=pathlib.Path(".").resolve();s="---\ntitle: \"Use <b>bold</b> here\"\n---\n\n# Title\n\n<b>body</b>\n";p=v._markdown(r).use(front_matter_plugin);print([(f.line,f.tag) for t in p.parse(s,{"page":"docs/adr/x.md"}) for f in v._block_raw_html("docs/adr/x.md",t)])'
[(7, '<b>'), (7, '</b>')]
```

The same probe without the plugin prints `[(2, '<b>'), (2, '</b>'), (7, '<b>'), (7, '</b>')]`: the tag
of line 2 is the metadata line, which is a heading of the page without the plugin. The test of
`tasks.md` drops the `# Title` line and its empty line, so its body tag is on line 5.

`vue_pages` imports `markdown_it` at module level (`src/devops_cli/docs/vue_pages.py:24`), and
`src/devops_cli/roadmap/adr.py:38` imports `front_matter_plugin` at module level, so the import sits
at the end of the third-party block of `vue_pages.py`, after `from markdown_it.token import Token`,
as `ruff` orders it.

The plugin sits in `mdit_py_plugins`, a dependency of `rich` and `textual` that `pyproject.toml:501`
lists in the `DEP003` allowlist. `uv.lock:2250` pins it, so no manifest changes.

The proof that the documents of this repository build in strict mode with the plugin: the same
`build_vue_docs_site()` call over the repository root, with `_markdown` patched to call
`.use(front_matter_plugin)` and `strict=True`, builds 184 pages and reports 0 raw HTML findings and 0
missing anchors. The page of `docs/adr/0001-github-is-the-roadmap-source` then starts with
`<h1 id="github-is-the-roadmaps-source-of-truth">GitHub is the roadmap's source of truth</h1>`.

### Rejected alternatives

- **Remove the front matter from the page text with a regular expression or a string rule before
  `_markdown` reads it.** The text then holds fewer lines than the source file, so `token.map[0] + 1`
  (`src/devops_cli/docs/vue_pages.py:999`, `src/devops_cli/docs/vue_pages.py:1001`) and the byte
  count of a link (`src/devops_cli/docs/vue_pages.py:1288`) report the wrong line of a document that
  has front matter. That breaks the requirement "The raw HTML check reads no tag of the front matter
  and keeps each source line", and the 84 documents of the set are exactly the ones whose findings
  would move.
- **Read the front matter as a token in a block rule of this repository.** `mdit-py-plugins` is open,
  maintained and already in the environment, and `src/devops_cli/docs/adr_path_history.py:38` uses
  this same plugin for these records. A rule of our own would need its own dashes handling, its own
  render rule and a new test for each edge, and AGENTS.md rule 3 puts the open tool first.

## Risks / Trade-offs

- [The plugin's rule placement changes the reading of a `---` in another position] → The plugin
  reads the block only at the start of the document. Proof:
  `_markdown(...).use(front_matter_plugin).render("a\n\n---\n\nb\n")` renders
  `<p>a</p>\n<hr />\n<p>b</p>\n`. The test of the horizontal line of a document with no front matter
  holds this.
- [The version of `mdit-py-plugins` is a transitive dependency that Renovate may bump] → The plugin
  has no configuration, and the test of the front matter page fails if a bump changes the rule.

## Migration Plan

None. No stored value, setting or page address changes. The built site is generated again on the next
build.

## Open Questions

None.
