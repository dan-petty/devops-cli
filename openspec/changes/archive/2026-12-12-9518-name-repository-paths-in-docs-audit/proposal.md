# Proposal: #9518

## Why

The docs-audit step gives wrong path keys for a repository with no Markdown config (#9518). `_run_rumdl` wrote the fallback config `rumdl-default.toml` to the work folder, the parent of the clone, and rumdl then named each page from that folder: `repo/README.md` in place of `README.md`. 8 of the 9 repositories of `service.repos` have no Markdown config, so their finding issues would get the key and the title of a path that is not in the repository.

## What Changes

- In a clone with no Markdown config, give rumdl the options `--no-config --enable MD038,MD051,MD057` in place of the fallback config file.
- Delete `_DEFAULT_RUMDL_TOML`, its file write and the `work_dir` argument of `_run_rumdl`.

## Capabilities

### Modified Capabilities

- `roadmap-docs-audit`: rumdl runs with no config file in a clone with no Markdown config.

## Impact

- The rumdl groups of a repository with no Markdown config get keys and titles with the path in the clone, such as `README.md`.
- A repository with a Markdown config, such as devops-cli with `.rumdl.toml`, keeps its own config.
- The step writes no file outside the clone for rumdl.

The change fits one pull request. It shares the pull request of #8889, which edits the same file.

## Feasibility

- rumdl 0.4.2 (`.venv/bin/rumdl`) with `check --output-format json --no-config --enable MD038,MD051,MD057 README.md docs/guide.md` in a clone names `README.md`, prints `[]` with exit 0 for a clean file, and exits 2 for a missing file or a bad option. The skeptic pass of #8889 gives the same paths with rumdl 0.3.11 and 0.4.1, and `repo/README.md` with the fallback config file.

## Existing Tool Considered

rumdl gives `--no-config` and `--enable`, so the step needs no config file and no path fix. No new tool is necessary. Cost: about 20k agent tokens and 20 minutes.
