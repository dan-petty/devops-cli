# Proposal

## Why

`devops docs site build --renderer vue --strict` refuses some heading links that GitHub follows, and it writes an unencoded `#` into a link to a published folder, so a browser opens the wrong page. #12234 (closed) with #12223 (closed) gave the headings the ids of GitHub and added the check of each heading link; four inputs still differ (#12299). No document of this repository holds one of them, but each repository that uses the command can.

## What Changes

- The id of a heading follows the rule of `github-slugger` 2.0.0: lower case, then remove each character of the categories `No`, `Pd` except `-`, `Pe`, `Pf`, `Pi`, `Po`, `Ps`, `S*`, `Cc`, `Cf`, `Cn`, `Co` and `Z*` except the space, then replace each space with `-`. Combining marks (`M*`) and `_` stay, and no text is trimmed. So `## ⚙️ Installation` gets `\ufe0f-installation`, `## Lib ![b](https://example.com/b.svg)` gets `lib-`, `## Lib` keeps `lib` and `## हिन्दी` keeps its combining marks.
- The anchor check compares the anchor of the address that the Markdown parser gives the link, so the escape `my\_heading` names the heading `My_heading`. The warning still prints the link as the source holds it.
- Each internal Markdown link that the Vue build rewrites to a published page is percent-encoded with `quote`, as the site build writes the address of an image.
- `docs/SDLC.md` states the rule of the heading id and the percent-encoding of a link address.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the requirement "Vue heading ids match GitHub" states the category rule of the id and adds the scenarios of a variation selector, a terminal image and a Devanagari heading; the requirement "Strict Vue build rejects an absent heading anchor" compares the address of the link as Markdown gives it; the requirement "The Vue site build escapes each rewritten link address" percent-encodes the path of the address.

## Impact

`src/devops_cli/docs/vue_pages.py` (`_slugify`, `_inject_heading_ids`, `_missing_anchor`/`_missing_anchors`, `_address_links`), `tests/docs/test_vue_pages.py` (four new tests and one updated expectation) and `docs/SDLC.md`. No new dependency, no change of a command or an option, and no change of the Zensical stage, the navigation or the search index.

## Feasibility

Premise holds. On `main` at 0.461.13 the probes give:

- `_slugify("⚙️ Installation")` is `-installation`, `_slugify("हिन्दी")` is `हनद` and `_slugify("Lib ")` is `lib`, because `_SLUG_STRIP_RE` of `src/devops_cli/docs/vue_pages.py:75` removes every character that is not `\w`, `\s` or `-`, and `_slugify` of `src/devops_cli/docs/vue_pages.py:344` trims the text.
- A strict `build_vue_docs_site` over a temporary repository with the origin `https://github.com/example/demo.git` exits 1 with `The Vue docs site holds links to heading anchors that the target pages do not have: README.md:5 #%EF%B8%8F-installation`, with `README.md:5 #lib-`, and with `docs/start.md:3 guide.md#my\_heading`.
- The fourth case builds and its page holds `href="../../docs/c#/"` for the links `[x](c%23/)` and `[y](c%23/README.md)`.
- The issue names `_missing_anchor` and `_rewrite_internal_md_links` in `src/devops_cli/docs/vue_pages.py`. `_rewrite_internal_md_links` no longer exists; #12293 replaced it with `_address_links` of `src/devops_cli/docs/vue_pages.py:392`, which writes the path at `src/devops_cli/docs/vue_pages.py:412` with no percent-encoding. The fault that the issue describes is there.
- `uv run devops docs site build --renderer vue --strict` exits 0 on this repository and prints `✓ Built 184 pages`.

**Premise verdict:** holds

## Existing Tool Considered

The npm package `github-slugger` 2.0.0 holds the rule of the GitHub heading id. It covers the id only: it takes plain text, not a Markdown heading, and gives no anchor check and no percent-encoding of a path. The build runs in Python, so a call to it needs a Node process for each heading of each page. The alternatives block of #12299 records the Python package `github-slugger` (`https://deps.dev/pypi/github-slugger`, last activity 2022-12-12, not maintained) and its `in-use` verdict only says that the item names the tool; neither `pyproject.toml` nor `uv.lock` holds it. The change uses the standard library `unicodedata.category` for the id, and local code for the anchor check and the path encoding.

Cost to build instead: the rule is about 25 lines of Python, about 800 tokens to write, and about 1 hour of elapsed time to keep and fix it until it matches the tool. It adds no dependency and no Node process.

Internal code the change deletes: `_SLUG_STRIP_RE` (`src/devops_cli/docs/vue_pages.py:75`), `_SLUG_SPACE_RE` (`src/devops_cli/docs/vue_pages.py:78`) and the `text.strip()` of `_slugify` (`src/devops_cli/docs/vue_pages.py:344`).

The change fits one pull request.
