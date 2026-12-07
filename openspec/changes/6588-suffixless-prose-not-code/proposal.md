# Keep suffixless prose files out of reference links

## Why

Closes #6588. The reference step keeps a hit only when its file is code (`_is_code`). The test reads only the suffix of the path against `_PROSE_SUFFIXES`, so a prose file with no suffix passes as code. The live run in mode `plan` on release 0.223.0 linked three files named `NEWS` (of Yubico/python-fido2, hpjansson/chafa and gphoto/gphoto2) to #7328 as code. In the 7 days to 2026-12-06 the step verified about 1,050 links, and each wrong code hit costs a file read. In mode `on`, a wrong link goes into the item.

## What Changes

- `_is_code` drops a path whose suffix is in `_PROSE_SUFFIXES`, and also a path with no suffix when `identify.tags_from_filename(<file name>)` holds the tag `plain-text`. A path with a suffix keeps the old test, so `README.c` stays code.
- `identify==2.6.20` joins `[project] dependencies` at the version of `uv.lock`, because deptry refuses an import of a package that the project does not declare.
- `docs/roadmap/alternatives.md` states the rule.
- The capability `roadmap-alternatives-search` gains the scenarios.

## Capabilities

- `roadmap-alternatives-search`: the gate drops a suffixless prose file.

## Impact

`NEWS`, `README`, `CHANGELOG`, `LICENSE`, `AUTHORS`, `COPYING` and `NOTICE` cost no read and give no link. `Makefile`, `Dockerfile`, `Jenkinsfile`, `configure`, `HISTORY` and `TODO` stay code hits. `identify` is already in `uv.lock` through `pre-commit`, so no new package is installed.

## Feasibility

`identify.tags_from_filename` gives `plain-text` for the seven names above, `makefile`, `dockerfile` and `groovy` for the build files, no tag for `HISTORY`, and `c` with `plain-text` for `README.c` (checked with `uv run python` on identify 2.6.20).

## Existing Tool Considered

`identify` (https://github.com/pre-commit/identify, MIT), the file type library of pre-commit. It is in `uv.lock` and covers names with no suffix. The suffix list of the gate stays, because identify gives `markdown`, `rst` or `html` for most prose suffixes, not `plain-text`. A hand-written list of five names misses `COPYING` and `NOTICE` and the project must keep it.
