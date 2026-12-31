# Design

## Context

See `proposal.md` for the motivation. `_LinkFinder.destinations` parses each inline node with `tree-sitter-markdown` 0.5.4. `_DESTINATION_QUERY` captures `(inline_link (link_destination) @link)` and `(image (link_destination) @image)` (`src/devops_cli/docs/site.py:88-90`). `destinations` sets the image flag from the capture name (`src/devops_cli/docs/site.py:549-556`), and `_GitHubLinks.target` uses that flag to choose `raw` for an image and `blob` for a file (`src/devops_cli/docs/site.py:496`).

For nine images in one paragraph, the inline tree holds a text node `!` at byte 0-1 and an `inline_link` at byte 1-16 whose destination is `img/0.png`. The other eight images are `image` nodes. For `\![a](b.md)`, the tree holds a `backslash_escape` node over `\!` and then an `inline_link`.

## Goals / Non-Goals

**Goals:**

- Give each relative image destination in a paragraph of nine or more images a `/raw/` address.
- Keep a relative link after an escaped exclamation mark as a `/blob/` link.
- Keep the existing parser and destination byte ranges.

**Non-Goals:**

- Change the Markdown parser version or vendor parser grammar code.
- Change how reference definitions or literal links get their address.

## Decisions

### Decision: classify an inline link after an unescaped `!` as an image

In `_LinkFinder.destinations`, for a captured `link_destination` node whose parent is an `inline_link`, inspect the inline source at the start of that `inline_link`. A byte `!` immediately before the `[` of the link makes the destination an image when the `!` is not escaped. Count the consecutive backslashes directly before that `!`; an odd count means the `!` is escaped, and an even count means it is not. Leave every other capture as it is.

This local check uses the existing tree and keeps the destination byte range that the query returns. A normal short paragraph still gets its `image` node from the parser.

### Decision: keep `tree-sitter-markdown` 0.5.4

The newest release on PyPI is 0.5.4, which is the pinned version (`pyproject.toml:58`), and upstream issue #186 is open. A dependency bump has no fixed release to take. The local check fixes the classification without generated parser code or a fork.

## Rejected alternatives

- **Bump `tree-sitter-markdown`**: rejected because the PyPI JSON returned `0.5.4` as the newest release, and `pyproject.toml:58` already pins `0.5.4`. The alternatives check in #12294 records upstream issue #186 as open.
- **Vendor or patch the parser grammar**: rejected because it adds generated parser code and maintenance for one classification fault. The local check stays in `_LinkFinder` and uses the existing tree.
- **Wait for upstream issue #186**: rejected because the newest release has the defect and no fixed release exists. The local check is small and does not conflict with a later parser fix.

## Risks / Trade-offs

- A raw byte check treats `!` before an inline link as image syntax. By CommonMark this is an image, so a valid link after an escaped `!` stays a link through the backslash count.
- If a later parser release emits `image` nodes for the long paragraph, the capture already reports an image; the extra check does not change that result.

## Open Questions

None.
