# Proposal: #12294

## Why

The Zensical docs build changes each relative address to a repository file that the site does not publish. A link must get a `/blob/` address and an image must get a `/raw/` address. When a paragraph holds nine or more images, `_LinkFinder` in `src/devops_cli/docs/site.py` reports some images as links, so the browser loads an HTML page as an image and shows a broken image. #12294 reports this fault.

## What Changes

- In `src/devops_cli/docs/site.py`, change the image test in `_LinkFinder.destinations`: an `inline_link` whose `[` follows an unescaped `!` counts as an image. This covers the `tree-sitter-markdown` 0.5.4 parse where an image of a long paragraph becomes the text `!` and an `inline_link`.
- Keep `tree-sitter-markdown` pinned at 0.5.4. The newest release on PyPI is 0.5.4, and upstream issue #186 is open.
- Add a regression test in `tests/docs/test_site.py` through `stage_site` for paragraphs of 9, 12 and 20 images and for a link after an escaped exclamation mark (`\![a](b.md)`).
- Fits one pull request.
- The plan leaves out a direct test of `_LinkFinder.destinations`: `docs/TESTING.md` forbids a test that imports a private name. The regression test uses the public `stage_site`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the Zensical stage gives each image in a long paragraph a `/raw/` GitHub address, and keeps a relative link after an escaped exclamation mark as a `/blob/` link.

## Impact

- Changed source: `src/devops_cli/docs/site.py`.
- Tests: `tests/docs/test_site.py`.
- No command, option, message, manifest, document or dependency changes.
- No new network egress at run time. The check reads only the Markdown text that the stage parses.

## Feasibility

**Premise verdict:** holds

- A run in this checkout on 2026-12-31 with `tree-sitter` 0.27.0 and `tree-sitter-markdown` 0.5.4 called `_LinkFinder().destinations` on paragraphs of 9, 10, 12 and 20 images. It reported `img/0.png` as a link for 9, `img/1.png` for 10, `img/3.png` for 12, and `img/3.png` and `img/11.png` for 20. For 1, 7 and 8 images it reported none. For `\![a](b.md)` it reported the destination `b.md` as a link.
- The query in `src/devops_cli/docs/site.py:88-90` captures only `inline_link` and `image` destinations, and `destinations` sets the image flag from the query capture at `src/devops_cli/docs/site.py:549-556`.
- The PyPI JSON for `tree-sitter-markdown` returned `0.5.4` as the newest release. The alternatives check in #12294 records upstream issue #186 as open and records that no newer release holds the fix.
- The change needs no cluster, metric store or provider account. Every proof runs offline against the repository files and the local parser.

## Existing Tool Considered

`tree-sitter-markdown` 0.5.4 is the project parser. The issue alternatives check records that it parses Markdown images correctly in short paragraphs but misparses the first image of a paragraph with nine or more images, that no newer release holds the fix, and that upstream issue #186 stays open. The change keeps the tool and adds an escape-aware classification check to `_LinkFinder`. Cost to build and keep that local check: about 2,000 tokens to build, 1,000 tokens to keep and fix, and 30 minutes elapsed. Rejected: patch or vendor the parser grammar, which adds generated parser code to the repository. Internal code deleted: none; the change corrects the image flag in `_LinkFinder.destinations`.
