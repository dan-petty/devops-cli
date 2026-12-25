# Design

## Context

- `scan_injection_paths` (`src/devops_cli/security/prompt_injection.py:295-304`) walks each path with `_collect_target_files` (`:283-292`), which yields the files that `_is_unpruned_file` (`:273-281`) accepts. The rule tests `set(path.parts)` of the whole path, so it sees every folder from the filesystem root. It drops a file whose path holds a part that starts with a dot and a file whose path holds a name of `PRUNED_DIR_NAMES` (`:47-58`).
- `scan_injection_file` (`:261-270`) reads one file and returns no finding when the read raises `OSError`. `devops scan injection` scans a file target with `scan_injection_file` and anything else with `scan_injection_paths` (`src/devops_cli/commands/scan.py:676-682`), then builds a report and prints `MESSAGES.scan.injection_passed` when the report holds no finding (`:685-699`).
- `run_complexity_scan` (`src/devops_cli/security/complexity.py:45-80`) returns `[]` for a path that is neither a `.py` file nor a directory (`:63-64`), takes the `.py` files of a directory from `list_repo_files` (`:62`), and continues past a file whose read or parse fails (`:66-71`). `devops scan complexity` prints `Code complexity within standard limits.` when it gets no finding (`src/devops_cli/commands/scan.py:482-484`).
- `list_repo_files` (`src/devops_cli/core/repo.py:695-723`) runs `git ls-files --cached --others --exclude-standard` inside a repository, so a file that `.gitignore` excludes is not a candidate of the complexity scan; outside a repository it walks the folder.
- The probes of `proposal.md` show that a target below `.hidden` or `node_modules` reads no file, that a target that does not exist reads no file in either command, and that a `.py` file with a syntax error gives 0 findings.
- The exit path of a command is the wrapper of `new_typer` (`src/devops_cli/core/cli.py:600-604`): it prints each `DevOpsCLIError` that a command raises with `print_error`, which writes each error to stderr (`src/devops_cli/output/console.py:248`), and exits with the `exit_code` of the error.

## Goals / Non-Goals

**Goals:**

- The hidden-folder rule and the pruned-folder rule test only the parts of a file path below the scan target.
- A target that does not exist exits 1 in `devops scan injection` and in `devops scan complexity`, with an error that names it.
- Both commands print the number of files that they read in every output format, and exit 1 when it is zero.
- `devops scan complexity` prints the path of each file that it could not read or parse in every output format.
- Each case has a test that fails on the tree before the change.

**Non-Goals:**

- No change of the injection detectors, of the severity thresholds, of the SARIF output or of the dry-run class of the two commands.
- No change of the help text, of an option or of the shape of a serialized document.
- No new message for a file that the injection scan cannot read: the issue asks the complexity scan to name such a file.
- No new job or hook that runs `devops scan injection`.

## Decisions

### The path rules measure below the scan target

`_is_unpruned_file(path: Path, base: Path) -> bool` tests `path.relative_to(base).parts` in place of `path.parts`. `_collect_target_files(target)` passes `target` as the base for the children of a directory target, and yields a file target itself with no rule: no part of a path lies below a named file, so a person who names `.hidden/a.md` reads it. The probe `Path('a.md').relative_to(Path('a.md')).parts` is `()`.

The rule keeps its effect below the target: `devops scan injection .` still skips `.git`, `.venv`, `node_modules`, `.pytest_cache` and a folder that starts with a dot, because those parts lie below `.`. Evidence that the base is the defect and the reader is not: `scan_injection_paths` gives 1 finding for `<probe>/normal` and 0 for `<probe>/.hidden`, while `scan_injection_file` on `<probe>/.hidden/a.md` gives 1 finding.

### The scan functions raise on a missing target, and the commands raise on zero files

Two subclasses of `SecurityError` join `src/devops_cli/exceptions/security.py`. Both keep the exit status 1 of `DevOpsCLIError` and declare an `error_code`:

| Class | `error_code` | Message |
| :--- | :--- | :--- |
| `ScanTargetMissingError(target)` | `SCAN_TARGET_MISSING` | `The scan target '<target>' does not exist.` |
| `ScanReadNoFilesError(target)` | `SCAN_READ_NO_FILES` | `The scan read zero files under '<target>'.` |

`scan_injection_target` and `run_complexity_scan` raise `ScanTargetMissingError` when the target does not exist. The issue's step 5 calls `run_complexity_scan` on a missing path, so the scan function answers for that input and not only the command; the injection scan takes the same rule so that the two commands agree.

`_require_files_read(files_read: int, target: Path)` in `src/devops_cli/commands/scan.py` raises `ScanReadNoFilesError` and both commands call it. It runs in every output format after the count line and, for `scan complexity`, after the lines that name the unparseable files. The library does not raise this error: the command prints the unparseable lines before it raises. A folder whose only Python file has a syntax error has `files_read` 1 and exits 0, because the scan read that file.

A command raises the error and does not report it (`CONTRIBUTING.md:33`), so the wrapper of `core/cli.py:600-604` prints the message and sets exit 1.

### The scans return a result that carries the number of files read

`InjectionScanResult(findings, files_read)` joins `src/devops_cli/security/prompt_injection.py`, and `ComplexityScanResult(findings, files_read, unparseable)` joins `src/devops_cli/security/complexity.py`. Each is a frozen dataclass with the docstring of its fields; `unparseable` holds the path of each candidate file whose read or parse failed.

`scan_injection_target(target: Path, canaries: Sequence[str] = ()) -> InjectionScanResult` replaces `scan_injection_paths` and `scan_injection_file`, and `_collect_injection_findings` (`commands/scan.py:676-682`) goes with them. The scan counts a file in `files_read` when the text read returns; a file whose read raises `OSError` is not counted, because the scan read nothing of it. `_read_text(path) -> str | None` holds that one read.

`run_complexity_scan` counts a file in `files_read` when its text reads, and puts the path of a candidate whose read or parse fails into `unparseable`. A Python file with a syntax error therefore counts in `files_read`, because the scan read it, and it does not make the command fail as a scan that read zero files. The steps of the loop move into helpers: `_python_files(target) -> list[Path]` and `_read_and_parse(py_file) -> tuple[ast.Module | None, bool]`, which returns the read flag with the tree. `run_complexity_scan` counts 8 of the McCabe cap of 10 today (`devops_cli.core.code_metrics.measure_tree`), so the helpers keep it below the cap.

`scan_complexity` and `scan_injection` keep the `Finding` list that they render: they pass `result.findings` to `build_report` and to `_render_scan_results_table`.

### The count and the unparseable names go to stderr in serialized output

`MESSAGES.scan` gains two texts (`src/devops_cli/lang/en/messages.py`, `ScanMessages`), and `scan.py` prints them with `print_muted` and `print_warning`. Both helpers accept `to_stderr=True` (`src/devops_cli/output/console.py:484-520`):

| Message | Text |
| :--- | :--- |
| `files_read` | `Files read: {count}.` |
| `complexity_unparseable` | `Could not parse {path}.` |

The requirement "JSON stdout parses" of `openspec/specs/scan-json-stdout/spec.md` holds one JSON document on stdout for a serialized run and forbids a progress line on stdout. The count line and the unparseable lines therefore go to stderr when the format is not table, and to stdout when it is table. The issue criterion makes no exception for a serialized run, so every format prints the count. A serialized run still writes `Files read: 1.` and `Could not parse broken.py.` to stderr, and its stdout stays one JSON document. A serialized run raises the zero-file error after the count line on stderr and before it emits its document. The document of `scan complexity` stays a list of findings, which `tests/core/test_scan_complexity.py:86-88` asserts.

### The tests that the change adds and the tests that it corrects

The new tests, each of which fails on the tree before the change:

| File | Case |
| :--- | :--- |
| `tests/security/test_prompt_injection.py` | a target below `.hidden`, a target below `node_modules`, a hidden folder below the target, a pruned folder below the target, a named hidden file, a missing target |
| `tests/commands/test_scan_injection.py` | the finding of `devops scan injection .hidden`, a missing target, `Files read: 1.`, zero files, the count on stderr with `--json`, and zero files with `--json` |
| `tests/core/test_scan_complexity.py` | the count of files read, a file that cannot be parsed and a missing target, each through the library and through the CLI, a folder whose only Python file cannot be parsed through the CLI, a folder with no Python file through the CLI, the count and the unparseable line on stderr with `--json`, and zero files with `--json` |

The present tests that assert the silent pass, and how each changes:

- `tests/commands/test_scan.py:127` runs `scan complexity` and `scan injection` on an empty `tmp_path` and expects exit 0. It writes `sample.py` into `tmp_path` for those two commands, so each reads one file.
- `tests/commands/test_scan_injection.py:91` runs the dry run on an empty `tmp_path`. It writes a clean file into `tmp_path` first.
- `tests/core/test_scan_complexity.py:192` and `:209` expect `[]` for an unparseable file and for a `.md` file. They assert `unparseable == ("broken.py",)` with `(files_read, findings) == (1, [])` for the `.py` file, and `(files_read, findings) == (0, [])` for the `.md` file.
- `tests/core/test_scan_complexity.py:73`, `:203` and `:265` read the `Finding` list of the result, and `tests/ai/agents/test_security_sandbox_and_protection.py:230` runs the scan on a folder that holds only a symlinked `.py` file: it adds a real `ok.py` to that folder, gives the outside file a function over the cap and asserts `(files_read, findings) == (1, [])`, which shows that the scan read the one file and skipped the symlink.
- `tests/security/test_prompt_injection.py:110-124` calls `scan_injection_paths`; it calls `scan_injection_target` and asserts the findings and the count.

### The proof that the new tests fail before the change is a property of the pull request

The issue asks for a test of each case that fails on the code of today. No test in the merged tree can assert how its own file behaved before the change, so the delta holds no such requirement; the tasks give the order (test, then implementation) and the check `fail-to-pass` of the pull request replays the new tests on the base (`.github/workflows/fail-to-pass.yml`).

## Rejected alternatives

- **Add the dot folders of common checkouts to an allowlist, such as `.claude` and `.github`.** `PRUNED_DIR_NAMES` (`prompt_injection.py:47-58`) is the table of folders that the scan never reads; a second table of folders that hold checkouts would not cover a checkout under any other dot folder, and the probe of the issue uses `.hidden`. The rule has one cause: the base of the comparison.
- **Measure below `Path.cwd()`.** `devops scan injection <path>` and `devops scan complexity <path>` take a target anywhere, so a target outside the current folder would need a comparison that no part of the path satisfies. The target is the base.
- **Use the parent folder as the base of a file target.** A scan of `<folder>/.hidden/a.md` or of `<folder>/node_modules/a.md` would then read no file and exit 1 on a file that the person named. Evidence: `scan_injection_file` on `<probe>/.hidden/a.md` gives 1 finding.
- **Count a complexity file only when `ast.parse` returns a tree.** A folder whose only Python file has a syntax error would then report `Files read: 0.` and exit 1, although the scan read the file and named it. The count of files read is the number of files whose text the scan took.
- **Count the files that the walk yields.** `scan_injection_file` returns `[]` when the read raises `OSError` (`prompt_injection.py:266-269`), so the count would report a file that the scan never saw. The count of files read is the number of files whose text the scan took.
- **Raise `ScanReadNoFilesError` inside the scan functions.** `devops scan complexity` on a folder whose only Python file has a syntax error would then exit 1 before it names that file, which the requirement "The complexity scan names each file it cannot parse" requires. Evidence: `complexity.py:62` takes the file list before the parse loop at `:65-71`, so the command decides after the loop.
- **Print the count and the unparseable lines only in table output.** The issue asks both commands to print the number of files that they read and names no exception for `--json` or `--format`; a serialized run would hide the count and a broken Python file. The requirement "JSON stdout parses" (`openspec/specs/scan-json-stdout/spec.md:8-9`) forbids only a progress line on stdout, so stderr carries the two lines and stdout stays the document.
- **Print the count and the unparseable lines to stdout ahead of the JSON document.** The requirement "JSON stdout parses" (`openspec/specs/scan-json-stdout/spec.md:8-9`) makes stdout one JSON document with no line ahead of it, so `json.loads` of stdout would fail. The stderr stream keeps the document parseable.
- **Wrap the `--json` document of `scan complexity` in an object that holds the count.** `tests/core/test_scan_complexity.py:86-88` asserts the list shape (`"[]" in res.output or "location" in res.output`), and no consumer reads the document of this command outside its tests.
- **Report the two errors with `print_error` and `raise typer.Exit(1)` in the commands.** `CONTRIBUTING.md:33` requires a `DevOpsCLIError` subclass from a command, which the wrapper reports; the two commands would also hold a second copy of each text.
- **A new capability for the injection path rules.** They describe the scanner that `prompt-injection-detection` already holds (`openspec/specs/prompt-injection-detection/spec.md`), so the delta adds them there and creates a capability only for the rules that both commands share.

## Risks / Trade-offs

- A scan of a folder that holds no readable file now exits 1. That is the intent of the issue, and no job, hook or workflow of the repository runs either command (the issue says so, and `git grep -n "scan injection\|scan complexity" -- .github k8s Makefile scripts` gives no line).
- In a repository, `list_repo_files` drops a file that `.gitignore` excludes (`src/devops_cli/core/repo.py:657-660`), so a target of only ignored Python files reads zero files and exits 1. The rule of the candidate files is unchanged; a person sees the count and the error that name the target.
- The error of a run goes to stderr through `print_error` of the wrapper (`core/cli.py:600-604`, `output/console.py:248`), as it does for every command of this repository, so `devops scan complexity --json` on a missing target writes the error text to stderr and leaves stdout empty. The requirement "JSON stdout parses" says today that each serialized run writes one document, so its MODIFIED text now names this case: a run that an error ends before its report writes the message of the error to stderr and no document.
- The MCP dispatcher joins stdout and stderr of a command (`src/devops_cli/ai/mcp/dispatcher.py:195`), so the answer of the tools `scan_complexity` and `scan_injection` in JSON format gets the count line after the document. `_bound_output` (`src/devops_cli/ai/mcp/server.py:134`) parses the text of each tool, so such an answer is no longer JSON for it: over 4000 characters it is cut at a line, with no `_meta.dropped`. A model reads the answer, and the count tells it whether the scan read a file, so the change accepts this. The requirement of `openspec/specs/mcp-tool-output/spec.md` covers only text that parses, so it stays true.
- The help text of the two commands names none of the rules that this change adds. `docs/commands/scan.md` and `docs/CLI_REFERENCE.md` stay correct: each describes the target argument and the options, which do not change. The messages name the count, the missing target and the unparseable file. `docs/ERRORS.md` gets a row for each of the two error classes, because the generator lists each subclass of `DevOpsCLIError`.

## Open Questions

- A file that the injection scan cannot read (`OSError`) is not counted and is not named, so a target of one unreadable file fails with `The scan read zero files` and no line that names the file. The issue asks the complexity scan to name such files and asks nothing of the injection scan; a later change could give the two scans one answer.
