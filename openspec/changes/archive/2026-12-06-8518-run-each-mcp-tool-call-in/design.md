# Design

## Context

- The seam is `McpDispatcher` (`src/devops_cli/ai/mcp/dispatcher.py:235-253`): one `devops` argv in, one exit code and one text out, plus a `ResourceSubscriptionManager`. `install_mcp_dispatcher` and `reset_mcp_dispatcher` set and clear it, `get_mcp_dispatcher` returns it, and `tests/support/fakes/mcp_dispatcher.py` is `DispatcherFake`. The floor calls `reset_mcp_dispatcher` after each test.
- Its callers are every MCP tool through `_run_mcp_cmd` (`src/devops_cli/ai/mcp/server.py:59-72`), the resources of the server, and the agent tools of `src/devops_cli/ai/tools/mcp_bridge.py`, which hands the same tool functions to a pydantic-ai agent. So a dry-run parent can reach the dispatcher without an MCP client.
- The process seam is `run_subprocess` (`src/devops_cli/core/process.py:1471-1486`) over the active `ProcessRunner`. `DefaultProcessRunner.run` (`:1215-1301`) plans a command in a dry run unless `local_read` or a read intent is set (`:1228-1242`), builds the child environment with `build_subprocess_env` (`:129-166`, `:168-200`), starts the child with `_run_child` (`:726-753`), and stops the child and its descendants with `_stop_tree` (`:774-...`) before it raises a timeout or another error (#8401). It catches `FileNotFoundError` alone and answers exit code 127 (`:1272-1295`).
- The tests' floor refuses a real program in every test (`tests/conftest.py:600-635`), and ADR 0007 keeps real child processes in the contract suite of the process runner alone (`docs/adr/0007-tests-double-only-process-edges.md:38`). `ProcessFake` records each `ProcessCall` (`argv`, `env`, `timeout`, `capture_output`, `local_read`, `stdin`, `isolate_env`) and scripts an answer, a delay or a side effect (`tests/support/fakes/process.py:37-72`, `:424-560`).
- The marker rules: a child gets the ambient `DEVOPS_CLI_*` names through `DEFAULT_ALLOWED_ENV_PREFIXES` (`src/devops_cli/core/process.py:141-147`), no glob of `DEFAULT_DENIED_ENV_PATTERNS` matches `DEVOPS_CLI_MCP_CALL` (`:149-164`), and `_is_env_override_refused` accepts it, so the caller may set it and a nested call passes it on.
- The in-process path exists only for the dispatcher: `_invoke_on_thread`, `_isolate_child_stdio`, `_read_stream`, `_dry_run_invocation` with `_DRY_RUN_LOCK`, `_dry_runs` and `_invocation_before`, `_format_in_process_error` with `_MAX_IN_PROCESS_ERROR_CHARS`, `_dispatch_tool_label`, and `CONST_MCP_DISPATCH_THREAD_NAME` with the floor fixture `finish_abandoned_dispatch_workers` that waits for the abandoned thread.
- `src/devops_cli/entry.py` is the child's entry: it marks the invocation of a command with its own `--dry-run` (`:48-50`) and, when `is_agent_caller()` is true, sets `TYPER_USE_RICH=0` (`:34-39`), so the plain help and error form follows the marker into the child.

## Goals / Non-Goals

**Goals:**

- Each MCP tool call runs one `devops` command in a child process that the process runner owns, so a timeout stops it and no thread, environment, descriptor or dry-run state of one call reaches the next.
- The child knows it serves an MCP tool call, so the help form, the error form and the `mcp` caller of the usage-error ledger stay as they are.
- A dry-run parent keeps its reads and plans its writes, as it does today.
- A child that does not start gives the caller a tool error that names the command.
- The seam and the fake stay, and the MCP test suites start no real child.

**Non-Goals:**

- A concurrency limit above one. `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` is 1, and a higher value needs a measurement in the `mcp-server` image from the pod limits.
- Measuring the cost of a call in the image. That is follow-up work.
- Any change to the tool list, the published schemas, the timeouts of `CONST_MCP_EXPOSURE_TABLE`, the MCP server's transport, or the other edges that the tools use.
- A general process pool, a job queue or a sandbox for a tool call. The seam already starts one child.

## Decisions

1. **The child process.** `SubprocessDispatcher.dispatch` calls `run_subprocess([sys.executable, "-P", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE, *sub_args], input="", env={**(env or {}), CONST_MCP_CALL_ENV: "1"}, timeout=timeout, isolate_env=False, local_read=True, capture_output=True, text=True)` and returns the child's exit code and its combined output.
   - Rationale: `-P` keeps the current directory off `sys.path` as `-m` does not, the entry module is the one the repository starts itself with, `input=""` gives a command that reads stdin an EOF instead of the server's stdin, `capture_output` gives the pipes that `_isolate_child_stdio` built by hand, and `text=True` decodes with the replacement character as the runner does.
   - Alternative rejected: `sys.executable -m devops_cli.main`. It starts a different entry, which does not mark the dry-run invocation of a command's own `--dry-run` and does not set the plain form for an agent caller.
   - Alternative rejected: `["devops", ...]` from PATH. It needs the console script of the environment that runs the server and loses `sys.executable`.
2. **The marker.** `CONST_MCP_CALL_ENV` is `DEVOPS_CLI_MCP_CALL` in `src/devops_cli/config/constants.py`, in the place of `CONST_MCP_DISPATCH_THREAD_NAME`; the dispatcher sets it to `1` in the child's environment; `in_mcp_call()` returns `_MCP_CALL.get() or bool(os.environ.get(CONST_MCP_CALL_ENV))`.
   - Rationale: a context variable does not cross a process boundary, and the `DEVOPS_CLI_` prefix carries the marker through a nested call. `is_agent_caller()` then answers true in the child, which gives the plain form and the `mcp` caller of the ledger.
   - Alternative rejected: a CLI option on the entry point, such as `--mcp-call`. It changes the argv that `docs check` resolves and the argv that the tool tests read, for a fact about the caller that the environment already carries.
3. **A dry-run parent.** The request sets `local_read=True`, and a comment on the call states why: without it the runner plans the whole call, starts no child and returns empty stdout, so no tool would run in a dry-run parent, also a read-only one; with it the child starts, inherits `DEVOPS_CLI_DRY_RUN` through `isolate_env=False` and plans its own writes, as the in-process command does today.
   - Rationale: `ProcessFake.run` holds the same rule (`tests/support/fakes/process.py:519-534`), so the case is red until the dispatcher sets the flag.
   - Alternative rejected: `intent="read"`. It says that the call is a read, which is false for a tool that writes, and it would print no dry-run line for the same reason while claiming the wrong fact.
4. **The timeout.** `except subprocess.TimeoutExpired` returns `(124, f"Command timed out after {timeout} seconds: {target}")`, where `target` is `" ".join(cmd)` or `devops <sub_args>`.
   - Rationale: the runner stops the child tree before it raises (#8401, `tests/core/test_process_contract.py::test_a_survivor_and_its_grandchild_in_another_session_get_sigkill_after_the_stop_grace`), so the 124 is the whole truth and no thread or child survives the call. The text is the one the contract case and the tool case already expect.
5. **A start that fails.** `except OSError` returns `(1, f"Could not start {path}: {type(exc).__name__}: {exc}")`, where `path` is `resolve_command_path(sub_args)[0]`, such as `devops gh`.
   - Rationale: `E2BIG` from an argument of 128 KiB or more reaches the dispatcher, the runner catches only a missing program, and the caller needs the tool's name to correct the call. The text goes to the caller, not to a log record.
   - Alternative rejected: let the `OSError` propagate. The MCP client gets an internal error and no tool name.
6. **The records.** The timeout and the failed start each write one `logger.warning` that names the command path and the class of the error, and the finished call writes one `logger.debug` with its duration. No record holds an argument value or the message of an error, as the comment above the dispatcher already states for the CodeQL alerts that the release v0.2.22 met.
   - Rationale: `resolve_command_path` returns command names only, and it is what the timeout warning uses today. It replaces `_dispatch_tool_label`, which needed the Typer app of the parent.
7. **One call at a time.** The dispatcher holds a `threading.BoundedSemaphore(DEFAULT_MCP_MAX_CONCURRENT_COMMANDS)` for the length of a call, and the value is 1.
   - Rationale: it keeps the one-call limit of today's `self._lock`, and the semaphore takes a larger value when a measurement justifies one. Two calls in one workspace race on `.git/index.lock` and the config file, so a higher value is not free.
   - Alternative rejected: keep a `Lock`. The value of the limit then lives nowhere, and the follow-up measurement would rewrite the lock.
8. **The name and the deleted code.** `SubprocessDispatcher` replaces `InProcessDispatcher`, `get_mcp_dispatcher` builds it, and `reset_mcp_dispatcher` only clears the singleton, because the dry-run counters are gone. `_combine_output_parts` stays: it keeps the order of stdout and stderr and drops a repeated part.
   - Rationale: the old name states that the command runs in process, which is no longer true, and six docstrings say the same. The deleted names exist only for the thread path.
9. **The tests.**
   - The contract suite runs each case over `DispatcherFake` and over `SubprocessDispatcher`. On the real side the test scripts `process_fake` with the answer of the case and asserts the recorded `ProcessCall`, so both dispatchers are held to one mapping from an answer to `(exit code, text)` and no child starts. The `_hidden_command` helper and the `app` registration go: the argv reaches the fake, and the parent no longer imports the app for a label.
   - The red cases of the change: a timeout from `process_fake` returns 124 and the message; a dry-run parent records `local_read=True` and returns the fake's answer; an `OSError` returns 1 with the command path and the class; `in_mcp_call()` reads the marker; the module holds `SubprocessDispatcher` and no `InProcessDispatcher`; the request holds the entry argv, the marker, `isolate_env=False`, `capture_output` and an empty stdin; `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` is 1.
   - The 47 tests that dispatched for real move to `DispatcherFake` (census in the proposal). Each keeps the assertion that belongs to the tool, which is the argv it records, the reply it returns and the refusal it raises. An assertion that belongs to the command, such as a dial that the `web`, `valkey`, `docker`, `scanner` or `process` fake records, or an output that the command prints, moves to a test of that command through the `cli` fixture in the command's own test file, in the same task; where such a test already holds the behavior, the moved test keeps the argv assertion and the command test is not written twice. A moved test whose assertion is about the command and has no home is the case that the floor would otherwise prove by starting a real child, which ADR 0007 forbids.
   - Deleted: `tests/roadmap/intake/test_roadmap_intake_dry_run.py::test_the_mcp_mirror_dry_run_dispatched_in_process_exports_no_telemetry`, which proves the #412 behavior of `_dry_run_invocation` and proves nothing over a fake, because `tests/commands/test_entry_point.py` holds that behavior in the child; and the floor test of `finish_abandoned_dispatch_workers` with its fixture, which no thread needs.
   - `tests/telemetry/test_usage_errors.py::test_a_usage_error_of_an_mcp_tool_records_the_caller_mcp` sets the marker with `monkeypatch.setenv` and runs the command through the `cli` fixture, so the ledger is written in the test process and the caller `mcp` comes from the marker.
   - Alternative rejected: keep a real dispatch as a contract case. The floor refuses it, ADR 0007 keeps real children in the process contract suite, and the tree stop is proven there.
10. **The specs.** A new capability `mcp-dispatch` owns the child process, the marker, the dry-run rule, the start-failure error, the record rule and the default concurrency. `mcp-tool-timeout` REMOVES its timeout requirement and ADDS "Every MCP tool call stops at its timeout", because the old text bounds "external and in-process commands", and a MODIFIED block may not drop the scenario "An in-process command exceeds its timeout" that `openspec validate --strict` holds it to. `mcp-tool-secrets` REMOVES its in-process error requirement, because that text no longer exists.
    - Rationale: the child-process call is a behavior of its own that outlives this issue, and the two existing capabilities own the deadline and the secret hygiene of an answer, not the way a call reaches the CLI. The Purpose of `mcp-tool-timeout` says "in-process and external", so the change edits it in `openspec/specs/mcp-tool-timeout/spec.md`, which `openspec archive` keeps.

## Risks / Trade-offs

- **A Python start per call.** The issue records 0.9 to 2.1 s for `--version` and 2.5 to 4.4 s for `workspace -h` in the devcontainer under load, at 75 MiB of peak RSS; this plan did not measure them. The MCP client sees a slower answer for a command that does little, and the pod's 1 CPU and 1Gi of memory carry one child at a time.
- **A grandchild that holds the pipes.** `communicate()` waits for EOF, so an ssh `ControlPersist` master or another daemon that a command leaves behind makes the call wait until its timeout and return 124. The runner then stops the tree, which is the behavior the issue asks for.
- **The environment of the child.** `isolate_env=False` gives the child the whole ambient environment, as the in-process command has today. A nested `run_subprocess` still isolates by default and passes `DEVOPS_CLI_*` only. A secret in the server's environment is therefore visible to the child, which is the state before the change.
- **A changed error text for the MCP client.** A command that raises now reports its own message and exit code in place of `In-process execution error: <Class>: ...`. The masking of the answer stays in `_run_mcp_cmd`, and the start-failure text names the command path and the class of the error.
- **The test migration is the bulk of the change.** The floor fails a test that starts a real program, so a test that keeps dispatching for real fails at once with `process edge reached without a fake: python -P -m devops_cli.entry ...`; the migration cannot be forgotten silently.
- **The label of a warning costs an import.** `resolve_command_path` imports the module of the first word of the command in the parent, which the timeout warning already does today.

## Open Questions

- #8509, the MCP-visibility issue, is open, and the issue's step 1 names it with the shared files `tests/ai/mcp`, `tests/conftest.py` and `docs/TESTING.md`, which this change also edits. The branch is cut after #8509 merges; no other work of this change waits on it.
- The cost of one call in the `mcp-server` image under load, and the value of `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` above 1 that a measurement would justify, are follow-up work of the tasks.
