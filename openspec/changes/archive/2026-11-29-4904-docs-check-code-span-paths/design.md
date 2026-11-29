# Design

## Decisions

1. **Single git invocation via `run_subprocess`**: `collect_tracked_paths(root)` invokes `git -C <root> ls-files -z` once per `check_documented_paths` call, building exact sets of tracked files, ancestor directory prefixes, top-level names, `src/devops_cli/<pkg>/` suffix maps, known tracked file extensions, and basename lookup lists.
2. **Line-by-line inline span parser**: Scans outside triple-backtick/tilde fences to preserve exact 1-based line numbers and checks immediately trailing inline emphasis (`*(target...)` / `_(target...)`) without regex ambiguities across wrapped paragraphs.
3. **Strict non-allowlist filtering**: Ignores bare file names (no `/`), whitespace tokens, non-line colons (Docker tags/URLs), multi-placeholder paths (runtime paths), slash tokens without known extensions/globs/trailing `/`, and package-prefix paths whose extension does not exist under `src/devops_cli/<pkg>/` (e.g. `server/sched.go`). Uses `removeprefix` nowhere for `.` or `..` so `./AGENTS.md` and `.git/` do not collide with package directories.
4. **Prompt class deferral**: Only `CONST_DOCS_CLASS_HAND_WRITTEN` documents are inspected (`CONST_DOCS_CLASS_PROMPT` is deferred to `#7652`).
5. **Wiring into `DocGenerator.check_docs`**: Runs when `should_check_argv` is true (specifically `docs is None` unless overridden with `check_paths`), so synthetic `docs={}` argv unit tests without `.git` stay hermetic while CLI `devops docs check` and `devops ci --only docs` enforce the rule.

## Rejected alternatives

- **Allow-list of external/legacy paths**: Rejected because the specification forbids an allow list and requires fixing or rewording stale paths directly (`AGENTS.md` rule 11).
- **Checking via `tests/gate/` instead of `src/devops_cli/docs/`**: Rejected because `devops docs check` must surface path findings both interactively and in the `docs` gate row.
- **Checking files via `pathlib.rglob`**: Rejected because untracked/gitignored files would pass locally and fail cleanly checked-out CI runners.
