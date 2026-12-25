# Proposal

## Why

`devops scan injection` and `devops scan complexity` print a green result when they read no file, so a scan that did not run looks like a pass (#11304).

- `_is_unpruned_file` (`src/devops_cli/security/prompt_injection.py:273-281`) tests `set(path.parts)` of the path, so every folder from the filesystem root counts. One folder that starts with a dot, such as `.claude`, `.github` or the name of a checkout, hides every file below it. The same rule drops every file below a folder of `PRUNED_DIR_NAMES` (`prompt_injection.py:47-58`), such as `node_modules`, anywhere above the target.
- `scan_injection_paths` (`prompt_injection.py:295-304`) yields no file for a path that does not exist, and `scan_injection_file` (`prompt_injection.py:261-270`) returns no finding when the read raises `OSError`. Both cases give 0 findings and exit 0.
- `run_complexity_scan` (`src/devops_cli/security/complexity.py:45-80`) returns `[]` for a path that does not exist (`:63-64`) and for a target that is not a `.py` file, and skips a file whose parse fails with no message (`:66-71`). `scan_complexity` then prints "Code complexity within standard limits." (`src/devops_cli/commands/scan.py:482-484`).

## What Changes

- **The hidden-folder rule and the pruned-folder rule read only the path below the target.** `_is_unpruned_file` takes the scan target as its base and tests the parts of `path.relative_to(base)`. A directory target is its own base, so a file below a hidden folder or a pruned folder of the target is still skipped, and a folder above the target is not tested. A file target is read, because no part of a path lies below a named file.
- **A target that does not exist raises `ScanTargetMissingError`** from `devops_cli.exceptions.security`. `scan_injection_target` and `run_complexity_scan` raise it, so both commands exit 1 with `The scan target '<path>' does not exist.`
- **Each scan returns the number of files that it read.** `scan_injection_target` returns `InjectionScanResult(findings, files_read)` in place of `scan_injection_paths`, and `run_complexity_scan` returns `ComplexityScanResult(findings, files_read, unparseable)` in place of `list[Finding]`. `files_read` counts the files whose text the scan read. A file whose read raises `OSError` is not counted. A `.py` file that the scan read but could not parse is counted, and it appears in `unparseable`.
- **Both commands print the number of files that they read and exit 1 when it is zero.** The command prints `Files read: <n>.` in every output format: to stdout in table output, before the findings or the present success line, and to stderr in a serialized run (`--json`, `--format`). A count of 0 raises `ScanReadNoFilesError` (`The scan read zero files under '<path>'.`) after that line, so the command exits 1. A serialized run raises the same error before it writes its document, so its stdout is then empty and stderr holds the error.
- **`devops scan complexity` names each file that it cannot parse.** The command prints `Could not parse <path>.` for each entry of `unparseable`, with the same path rule that the location of a finding uses. It writes the line to stdout in table output and to stderr in serialized output.
- **Code deleted:** `scan_injection_file`, `scan_injection_paths`, `_collect_injection_findings` (`src/devops_cli/commands/scan.py:676-682`) and the deferred import at `:678`. `scan_injection_target` is the one entry point, for a file target and for a directory target.
- A consumer observes the change: a scan that read no file, or whose target is missing, now exits 1, and both commands print the count. The change therefore carries a spec delta: two ADDED requirements in the capability `prompt-injection-detection`, one MODIFIED requirement in the capability `scan-json-stdout`, and the new capability `scan-target-coverage` for the target rules that both commands share.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `scan-target-coverage`: what a file scan command reports about the target that it is given. A missing target fails, the command prints the number of files that it read, a scan that read zero files fails, and `devops scan complexity` names each file that it cannot parse.

### Modified Capabilities

- `prompt-injection-detection`: two ADDED requirements, "Hidden-folder rule reads the path below the target" and "Pruned-folder rule reads the path below the target". No present requirement changes: the detectors, the `devops scan injection` command and its SARIF and `--fail-on` behavior stay as the spec gives them.
- `scan-json-stdout`: the requirement "JSON stdout parses" says that a run that an error ends before its report writes the message of the error to stderr and no document. The wrapper of each command does this today (`src/devops_cli/core/cli.py:600-604`), and a scan that reads zero files now ends this way.

## Impact

- `src/devops_cli/security/prompt_injection.py`: `_is_unpruned_file`, `_collect_target_files`, `scan_injection_target` in place of `scan_injection_file` and `scan_injection_paths`.
- `src/devops_cli/security/complexity.py`: `ComplexityScanResult`, `run_complexity_scan` and the small helpers `_python_files`, `_read_and_parse` and `_display_path`.
- `src/devops_cli/exceptions/security.py`: `ScanTargetMissingError` and `ScanReadNoFilesError`.
- `src/devops_cli/lang/en/messages.py`: the messages `scan.files_read` and `scan.complexity_unparseable`.
- `src/devops_cli/commands/scan.py`: `scan_injection`, `scan_complexity`, the helper `_require_files_read`, and the import of `scan_injection_target`.
- Tests: `tests/security/test_prompt_injection.py`, `tests/commands/test_scan_injection.py`, `tests/core/test_scan_complexity.py`, `tests/commands/test_scan.py` and `tests/ai/agents/test_security_sandbox_and_protection.py`. The last three hold present tests that assert the silent pass and change with it.
- No new dependency, no option change, no manifest change and no help text change. The generated `docs/ERRORS.md` gets one row for each of the two new errors. The generated `docs/commands/scan.md` and `docs/CLI_REFERENCE.md` stay as they are.

## Feasibility

**Premise verdict:** holds

The tree at the branch point holds each defect that the issue names. The probes ran in this checkout (`openspec --version` 2.4.1, `uv run python -V` 3.15.3):

- With `U+202E` (RIGHT-TO-LEFT OVERRIDE) in `<probe>/normal/a.md` and `<probe>/.hidden/a.md`, `uv run devops scan injection <probe>/normal` prints `HIGH a.md:1 injection INJ002 Zero-Width Character Smuggling`. `uv run devops scan injection <probe>/.hidden`, `... <probe>/missing` and `... <probe>/node_modules/pkg` each print `✓ No prompt-injection smuggling vectors detected.` and exit 0.
- The library probe agrees: `scan_injection_paths` returns 1 finding for `<probe>/normal`, 0 findings for `<probe>/.hidden` and `<probe>/node_modules/pkg`, and `[]` for `<probe>/missing`. `run_complexity_scan(<probe>/missing)` and `run_complexity_scan(<probe>/iso/broken.py)` with the text `def f(:` each return `[]`.
- `uv run devops scan complexity <probe>/missing` and `... <probe>/broken.py` each print `✓ Code complexity within standard limits.` and exit 0.
- `git grep -n "scan_injection_paths\|_is_unpruned_file\|_collect_target_files\|_collect_injection_findings" -- src/ tests/` gives 15 lines in 4 files: the definitions and the uses of `src/devops_cli/security/prompt_injection.py`, `_collect_injection_findings` and its one call in `src/devops_cli/commands/scan.py`, one call in `tests/security/test_prompt_injection.py:123`, and the unrelated `_collect_target_files` of `src/devops_cli/ai/ast/graph.py:58`. No other caller reads the path rules.
- `git grep -n "run_complexity_scan" -- src/ tests/` gives 11 lines in 4 files: the definition, its one call at `src/devops_cli/commands/scan.py:475`, and 8 test lines.
- Present tests assert the silent pass and therefore change with it: `tests/commands/test_scan.py:127` runs `scan complexity` and `scan injection` on an empty `tmp_path` and expects exit 0; `tests/commands/test_scan_injection.py:91` runs the dry run on an empty `tmp_path` and expects exit 0; `tests/core/test_scan_complexity.py:192` and `:209` expect `[]` for an unparseable file and for a non-Python file; `tests/ai/agents/test_security_sandbox_and_protection.py:230` expects `[]` for a folder that holds only a symlinked `.py` file.
- `_is_unpruned_file` counts 3 of the McCabe cap of 10, `_collect_target_files` 6, `run_complexity_scan` 8, `scan_complexity` 4 and `scan_injection` 3 (from `devops_cli.core.code_metrics.measure_tree`, the counter of `devops scan complexity`). The branch that the count adds to `run_complexity_scan` takes it to 9 and a longer function would pass the cap of [Quality limits](../../../CONTRIBUTING.md#quality-limits), so the work moves its two steps into helpers (see `design.md`).
- `devops scan injection` has no caller in a job, a hook or a workflow of this repository, as the issue says.

## Existing Tool Considered

No open tool or library fails a scan on zero files for this repository's own two commands: the alternatives check of the item records verdict `none`, and the need is the exit code and the path rules of `src/devops_cli/security/prompt_injection.py` and `src/devops_cli/security/complexity.py`. The change repairs that code and adds no scanner. Written cost to build, keep and fix a tool that covers it: about 4k tokens and under 1 hour of elapsed time, and a tool would still not decide which files this project scans. Internal code deleted: `scan_injection_file` (`prompt_injection.py:261-270`), `scan_injection_paths` (`:295-304`) and `_collect_injection_findings` (`commands/scan.py:676-682`).
