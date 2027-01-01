# Proposal

## Why

The Vue docs site shows the YAML front matter of a document as a large heading. All 84 of the 184
published documents that start with `---` in this repository are under `docs/adr/`, so each of those
pages starts with a horizontal line and a heading that holds the whole metadata block, and the same
text is in `search-index.json`. `_markdown` in `src/devops_cli/docs/vue_pages.py:1041` has no rule
for front matter, so CommonMark reads the opening `---` as a horizontal line and the closing `---`
turns the lines between them into a heading (#12409). Related #12263 is closed, with its change in
the tree (commit `122e38e12`, pull request #12270); it keeps an HTML comment out of the site and
does not touch front matter.

## What Changes

- `_markdown` in `src/devops_cli/docs/vue_pages.py` uses `front_matter_plugin` of `mdit-py-plugins`,
  the plugin that `src/devops_cli/docs/adr_path_history.py:38` already uses for the same files. The
  plugin pushes one hidden `front_matter` token, so the renderer writes no text for the metadata,
  the raw HTML check gives no finding for a tag in it, and no source line moves.
- Two new tests in `tests/docs/test_vue_site_front_matter.py` call `build_vue_docs_site`: one reads
  the article HTML and `search-index.json` of a document with front matter and of a document with a
  horizontal line and no front matter; the other reads the raw HTML finding of a document whose front
  matter holds a tag and whose body holds a tag on line 5.
- The docstring of `_markdown` states the front matter rule next to the picture-pair and comment
  rules.

No document, command, option or message changes: the strict Vue build already accepts the documents
of this repository, and this change keeps it passing.

## Capabilities

### New Capabilities

None. The change extends an existing capability.

### Modified Capabilities

- `docs-site`: two ADDED requirements. The Vue site shows no text of YAML front matter on a page, in
  the search index, or from a horizontal line of the metadata, and keeps a horizontal line of the
  document body. The raw HTML check gives no finding for a tag of the front matter and names the
  source line of a tag after it. The existing requirement "Present published documents pass the
  strict Vue build" stays the proof that the repository documents build in strict mode.

## Impact

- Code: `src/devops_cli/docs/vue_pages.py` only (`_markdown`, and the docstring above it). The
  parser serves the page render, the search excerpt (built from the rendered body HTML at
  `src/devops_cli/docs/vue_pages.py:1178`) and the raw HTML check, so all three read the same block
  rule.
- Tests: a new `tests/docs/test_vue_site_front_matter.py`. No existing test changes.
- Dependencies: `mdit_py_plugins` stays a transitive dependency; `pyproject.toml:501` already lists
  it in the `DEP003` allowlist, so no manifest edit.
- Pages: the pages of the 84 documents under `docs/adr/`, their entries in `search-index.json`, and
  the heading ids of the site.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the real parser and the real documents on 2027-01-01, with
`markdown-it-py` 4.3.0 and `mdit-py-plugins` 0.7.0 (the version pinned in `uv.lock:2250`; the issue
names 0.8.0 as the published version of the alternatives check, and the locked version has the same
plugin).

- The count of documents with front matter is a probe of the published set:
  `uv run python -c "import pathlib;from devops_cli.docs import vue_pages as v;r=pathlib.Path('.').resolve();f=[x for x in v._discover_markdown_files(r) if (r/x).is_file()];print(len(f),len([x for x in f if (r/x).read_text().startswith('---\n')]),sorted({x.split('/')[0] for x in f if (r/x).read_text().startswith('---\n')}))"`
  prints `184 84 ['docs']`, and all 84 are under `docs/adr/`.
- The fault: the parser of `_markdown` on `docs/adr/0001-github-is-the-roadmap-source.md` renders
  `<hr />\n<h2>status: superseded\ndate: 2026-10-01\ndecision-makers: [owner]...`; the same parser
  after `.use(front_matter_plugin)` renders `\n<h1>GitHub is the roadmap's source of truth</h1>...`
  and parses the tokens `[('front_matter', [0, 8]), ('heading_open', [9, 10]), ...]`.
- The horizontal line of a document with no front matter stays:
  `_markdown(...).use(front_matter_plugin).render("a\n\n---\n\nb\n")` renders
  `<p>a</p>\n<hr />\n<p>b</p>\n`, and a document with front matter then a body `---` renders
  `\n<h1>Title</h1>\n<p>one</p>\n<hr />\n<p>two</p>\n`.
- The source line of a tag after front matter: for a source whose front matter is lines 1 to 3, a
  blank line 4 and a `<b>` tag on line 5, the `front_matter` token holds `map [0, 3]` and the
  paragraph token holds `map [4, 5]`, so `_block_raw_html` reports line 5 with or without the
  plugin. A tag inside the front matter gives findings at line 2 without the plugin (as part of the
  heading) and no finding with it.
- The strict repository build passes today:
  `uv run devops docs site build --renderer vue --strict` exits 0 and prints
  `✓ Built 184 pages into ...`.

## Existing Tool Considered

`front_matter_plugin` of `mdit-py-plugins` covers the need: it parses the metadata block between
dashes as one token whose render rule writes nothing, and the repository already ships and uses it
(`src/devops_cli/docs/adr_path_history.py:38`, `pyproject.toml:501`). The issue body records the
alternatives verdict `in-use` for it. This change builds no rule of its own: no regular expression
that strips the metadata, which would move every source line that the raw HTML check and the
missing-anchor check report, and no custom block rule.

No internal code is deleted. The change adds one plugin call and one docstring sentence to
`src/devops_cli/docs/vue_pages.py`.

## Open Questions

None. The design, the tests and the strict repository build answer each acceptance criterion of the
issue.
