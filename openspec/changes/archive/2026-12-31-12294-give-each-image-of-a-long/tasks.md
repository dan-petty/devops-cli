# Tasks

## 1. Confirm the parser release

Kind: other.

- [x] 1.1 Confirm that the newest release of `tree-sitter-markdown` is still `0.5.4` and that no newer release fixes the image misparse. If a newer release fixes it, stop and report that release instead of the local check. Verification: `$ uv run --no-sync python -c "import json, urllib.request; print(json.load(urllib.request.urlopen('https://pypi.org/pypi/tree-sitter-markdown/json', timeout=20))['info']['version'])"`
- [x] 1.2 Read upstream issue 186 in `tree-sitter-grammars/tree-sitter-markdown` and record in the pull request description that it is open and reports this fault. Post a report there only if the issue is closed and the fault remains. Verification: `$ uv run devops gh issue view 186 --repo tree-sitter-grammars/tree-sitter-markdown`

## 2. Classify images of a long paragraph

Kind: behavior.

- [x] 2.1 Add a failing regression test in `tests/docs/test_site.py` that uses `stage_site` on separate paragraphs with 9, 12 and 20 relative images to files outside the site and on a link after an escaped exclamation mark. The test asserts `/raw/` for every image and `/blob/` for the escaped link. Verification: `$ uv run pytest -n 4 tests/docs/test_site.py`
- [x] 2.2 Change `_LinkFinder.destinations` in `src/devops_cli/docs/site.py` so an `inline_link` whose `[` follows an unescaped `!` counts as an image. Count the backslashes immediately before `!`; an odd count keeps the destination as a link. Verification: `$ uv run pytest -n 4 tests/docs/test_site.py`
- [x] 2.3 Run the repository lint target over the changed files. Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12294-give-each-image-of-a-long` after every task is ticked and the checks pass.
- Pending an agent: after the merge, on `origin/main`, run `uv run devops docs site build --strict` and post in one comment on #12294 that the build exits 0.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
