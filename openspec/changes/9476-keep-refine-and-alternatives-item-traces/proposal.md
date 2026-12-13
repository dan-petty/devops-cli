# Proposal

## Why

Tempo still refuses some `roadmap-service` traces after #9266 (#9476). In the 24 h to 2026-12-11T14:35Z, Tempo logged `TRACE_TOO_LARGE` for 4 traces that hold `roadmap-service` spans, all from versions after the fix, and none of the 4 holds a root span. Two causes remain in devops-cli. The alternatives row runs each of its items in the trace of the row, with no item span (`src/devops_cli/roadmap/alternatives.py:2069`), so a row of 7 items goes past the 1,000,000-byte limit of Tempo. The source check of a refine item reads each cited file again for each source that cites it, with 2 git processes and 2 spans for each read (`src/devops_cli/roadmap/refine/refine.py:1110-1114`, `:2029-2047`), so its git spans alone hold 0.71 MB and 1.07 MB of 2 item traces.

## What Changes

- Each item of the alternatives row runs in a `service.item alternatives` span, the root of a trace of its own with one span link to the `service.row alternatives` span, as a refine item does since #9266. The trace of the row holds no item span.
- `plan_alternatives` takes `item_traces`, which only `_run_alternatives_adapter` gives, as `plan_refine` does. A check of the command line starts no item span and keeps its work in the trace of the command.
- The helper that runs one item in a trace of its own moves from `src/devops_cli/roadmap/refine/refine.py` to a new module `src/devops_cli/roadmap/item_trace.py`, which takes the lane name. The refine row and the alternatives row call it.
- The source check of a refine item reads the cited files at the item's sha in one `git cat-file --batch` process, and keeps each result by sha and path, so each different file costs at most one git process. A cited path that the sha lacks, and a cited path that is not a blob, map to no content, so the source check rejects it.
- `docs/TELEMETRY.md` names the alternatives item span (through `src/devops_cli/docs/generator.py`), and the Purpose of `roadmap-service-spans` names the item span of both lanes.
- A person who reads a trace observes the change: an item has its own trace, and an item trace holds fewer `subprocess.git` spans. The change carries a spec delta.
- The change deletes `_item_span` and `_end_item_span` from `src/devops_cli/roadmap/refine/refine.py`, the `cat-file -t` and `show` pair of `_read_git_file` there, and the imports that only those helpers used.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-spans`: two ADDED requirements, for the trace of one alternatives item and for the result that its span records, and one MODIFIED requirement, `Row span parent of model requests`, whose exception for the item span now names both lanes.
- `roadmap-refine/proposal`: one ADDED requirement, for the one read of each cited file by the source check of an item.

## Impact

- Code: `src/devops_cli/roadmap/item_trace.py` (new), `src/devops_cli/roadmap/git_blob.py` (new), `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/refine/refine_resolve.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/core/process.py` (the runner encodes a text `input` when `text` is False).
- Tests: `tests/roadmap/test_roadmap_alternatives_item_trace.py` (new), `tests/roadmap/refine/test_roadmap_refine_source_reads.py` (new), `tests/core/test_process.py`, and the test files that call `validate_proposal`, `_is_valid_source` or `_read_git_file`.
- Documents: `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`, `openspec/specs/roadmap-service-spans/spec.md` (its Purpose only).
- No dependency, no manifest and no setting.

## Feasibility

- `git cat-file --batch` gives the type, the size and the content of each spec in one process. `git --version` prints `git version 2.55.0` in the devcontainer, and `git cat-file --batch` on this checkout prints `03c01e3… blob 15845` for `HEAD:README.md`, `577e947… tree 37` for `HEAD:src`, and `76ef5d09d:nope.md missing` for a path that the sha lacks. `_read_many_at` (`src/devops_cli/docs/adr_path_history.py:110-122`) already reads many blobs this way (#9400), and `tests/docs/test_docs_adr_path_history.py:257-294` counts its batch calls.
- The premise holds in the source. At `c6c10310f`, the commit that the environment block of the issue names, `_read_git_file` sits at `src/devops_cli/roadmap/refine/refine.py:1099-1104` and `_is_valid_source` at `:2018`, as the issue says. The branch of this plan starts at `76ef5d09d` on `origin/main`, and the line numbers below are from that commit: `_read_git_file` at `:1110-1114` runs `git cat-file -t` and then `git show`, and keeps no result. It has 7 call sites (`:1152`, `:1334`, `:1381`, `:1406`, `:1413`, `:2039`, `:2478`), and `_is_valid_source` (`:2029-2047`) has 4 (`:2118`, `:2123`, `:2152`, `:5365`).
- `_item_span` (`:6595-6607`) and `_end_item_span` (`:6609-6617`) are the only code that starts a `service.item` span: `grep -c "service.item" src/devops_cli/roadmap/refine/refine.py` counts 4 lines, all inside those two functions. `src/devops_cli/roadmap/alternatives.py` holds no `work_span` and no `trace_span` call (`grep -c` counts 0), and its item loop is at `:2069`. The item span of the refine row runs in a trace of its own, with one link to the row span (`src/devops_cli/roadmap/work_span.py:34-51`).
- The 4 refused traces come from 2 lanes: the issue's table names `refine` for `1d638b…` and `11e09f…`, and `alternatives` for `ef6ec0…` and `28c517…`. The change covers those 2 lanes. `grep -c "^def _run_.*_adapter" src/devops_cli/roadmap/run.py` counts 18 rows of the Service; the other 16 rows keep their trace, and no refused trace of the window names one.
- The trace numbers are the measurements of the issue: `11e09f…` holds 1,256 spans and 1.76 MB, of which 674 `subprocess.git` spans hold 1.07 MB; 554 of those hang from the item root span that the trace lacks, 286 with `cat-file -t` and 244 with `show`, and the 244 `show` calls give 97 different `subprocess.stdout_bytes` values. `ef6ec0…` holds 1,106 spans and 1.48 MB, with 7 `invoke_agent` spans of 7 items under one parent span that the trace lacks.

## Existing Tool Considered

`git cat-file --batch` (https://github.com/git/git, NOASSERTION, last activity 2026-12-12) is the open, maintained tool that reads many blobs in one process. The alternatives check of the issue records the verdict `in-use`: the tool covers the repeated reads of the source check, it accepts many `<sha>:<path>` requests on stdin, and `_read_many_at` already uses it (#9400). It covers no trace of its own, no link from an item trace to a row span and no cache of a read result. The change therefore builds 2 small pieces in our code:

- `src/devops_cli/roadmap/git_blob.py`: the batch read of the cited files of one item, and the cache of each result by sha and path. About 70 lines with its tests, about 4,000 tokens and 2 hours to build, keep and fix.
- `src/devops_cli/roadmap/item_trace.py`: the item span that refine already has, moved out of `refine.py` with the lane name. About 30 lines, about 1,500 tokens and 30 minutes to build, keep and fix.

The change adds no dependency and no tool. The alternatives check also considered `dulwich` and rejected it: it gives no trace and no link, and the git batch mode covers the reads. The change deletes `_item_span`, `_end_item_span` and the `cat-file -t` and `show` pair of `_read_git_file` from `src/devops_cli/roadmap/refine/refine.py`, and the imports that only those helpers used.

This change fits one pull request.

## Dependencies

None.
