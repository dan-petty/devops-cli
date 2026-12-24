# Design

## Decisions

- **One table.** `STATE_ROWS` in `src/devops_cli/devcontainer/agent_state.py` names each piece of state with a kind: `keep`, `rebuild` or `credential`. The pattern of a `keep` row selects the files of an export, and it is also the only thing that an import accepts. So the two commands cannot disagree.
- **The archive uses the default names.** `CLAUDE_CONFIG_DIR` and `XDG_DATA_HOME` can move the folders on each workstation. An import finds the folder of its own workstation.
- **An import plans first.** `read_archive` and `plan_import` read and check each member before `apply_import` writes the first file. A refused archive changes nothing.
- **Settings and notes have different rules.** The first start of an agent writes a new `settings.json`, so a rule "the newer file stays" would never restore the settings. The import replaces them and keeps a copy. A newer note holds newer knowledge, so it stays.
- **A map must match.** A wrong old path would put the notes in a folder that no session reads, which is the fault that the change repairs. So a map with no folder in the archive is an error.
- **A secret keeps a file out.** A person can write a token in `settings.json` or in a note. `find_secret` finds the known forms. A token with no known form passes, so the documentation calls the archive private.

## Rejected alternatives

- **`autoMemoryDirectory` in place of `--map`.** The setting gives the memory a fixed folder. In the user settings, it is one folder for all projects, so the notes of each project share one `MEMORY.md`, of which a session loads only the first 200 lines or 25 KB ([memory docs](https://code.claude.com/docs/en/memory)). In the project settings, the repository would name a folder of the home of one person. Neither form helps for notes that are already in the folder of the old path.
- **The `data` filter of `tarfile`.** `extractall(filter="data")` stops a member that leaves the folder, but it writes `.ssh/authorized_keys` in the home folder. The import needs a stricter rule, and it needs the content of a member before it writes: to compare it, and to keep a newer note. `_keep_row` accepts only regular files of the `keep` rows, so no link and no `..` can lead out.
- **The hash of a long path.** Claude Code adds a hash to a name over 200 characters and documents no algorithm. The import refuses such a path and does not guess.
- **A new `canonical` path in the manifest of Kilo.** Kilo selects the folder by its name and does not read `canonical` (`identity()` and `owned()` in `packages/kilo-memory/src/storage/`). `/memory on` writes the manifest again. The documentation of Kilo says not to edit these files.
