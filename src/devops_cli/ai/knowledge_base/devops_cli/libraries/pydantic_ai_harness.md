---
applies_to:
  - "pkg:pypi/pydantic-ai-harness"
sources:
  - "https://github.com/pydantic/pydantic-ai"
  - "https://pydantic.dev/docs/ai/harness/"
reviewed: "2026-12-01"
tags:
  - "pydantic-ai-harness"
  - "pydantic-ai"
  - "agents"
  - "coder"
---

# Code Library: Pydantic AI Harness (Coding-Agent Capabilities)

## 1. Project References

| Resource | Endpoint / URL |
| :--- | :--- |
| **Official Documentation** | [pydantic.dev/docs/ai/harness](https://pydantic.dev/docs/ai/harness/) |
| **Public Git Repository** | [github.com/pydantic/pydantic-ai](https://github.com/pydantic/pydantic-ai), in the path `src/pydantic_ai_harness` |
| **Official PyPI Package** | [pypi.org/project/pydantic-ai-harness](https://pypi.org/project/pydantic-ai-harness/) |
| **DevOps CLI Integration** | [`src/devops_cli/roadmap/phases/agent.py`](../../../../../../src/devops_cli/roadmap/phases/agent.py) |

---

## 2. General Information & Architecture

**Pydantic AI Harness** is a library of capabilities for pydantic-ai agents. A capability adds tools, instructions and hooks to an `Agent`. The library is MIT licensed and is made by the maintainers of pydantic-ai.

In `devops-cli`, the agent of `devops roadmap implement` and of the model fix of the step `fix-checks` uses stock parts:

- `Coder` with `autonomy="max"`, `repo_context=True` and `sub_agents=False` gives an agent the file tools, the shell tools and the context controls. The agent loads the documents of the checkout.
- `Skills` over `.agents/skills`, and `WrapUpAtLimits`.
- `LocalWorkspace` of pydantic-ai gives the tools a checkout on this machine, with an environment that holds no secret.

The project builds no agent loop of its own. It builds only the task of the run, the hook run after it and its report.

---

## 3. Comparable Projects & Tradeoffs

| Tool | Strengths | Weaknesses | Why `devops-cli` Chose the Harness |
| :--- | :--- | :--- | :--- |
| **`pydantic-ai-harness`** | Same runtime as the rest of the project. Runs any pydantic-ai `Model`, so it runs the gateway's local models. | Releases are `0.x`, so the API can change between minor releases. | **Selected**: one agent runtime for the project (#2489). |
| **Claude Agent SDK** | Mature coding agent. | Second agent runtime. Needs Node and an Anthropic key. | Rejected on #2661. |
| **OpenHands, SWE-agent, Aider** | Full coding agents. | Each is its own runtime with its own container needs. | Rejected on #2661. |

---

## 4. Key Concepts & Core Patterns

1. **Version pin.** Each release of the harness pins `pydantic-ai-slim` to the release with the same minor number: harness `0.N` fits `pydantic-ai` `2.N`. Move the two pins in `pyproject.toml` together, and let `uv.lock` record them.
2. **Workspace.** `Coder` fails at the start of a run that has no workspace. Attach `LocalWorkspace(<dir>)` next to it.
3. **Tuning `Coder`.** `Coder` is a combined capability. `visit_and_replace` swaps one of its parts. The project swaps only the compaction threshold of `Coder` for a `CompactionThreshold` with the same share and the `context_window` of the task.
4. **`delegate_task`.** `Coder(sub_agents=False)` leaves it out, so the usage limits of a run cover all its work.
5. **Instruction files.** `Coder(repo_context=True)` loads `AGENTS.md` and similar files of the checkout into the context.
6. **Shell checks.** `Shell` tests the first word of a command against `allowed_commands`, and tests `denied_operators` as text in the command. The harness states that these checks are best-effort and are not a security boundary. Isolation comes from the environment of the process. A command such as `uv run python -c` still runs code, and a process of the same user can read the environment of the job. So `devops roadmap implement` runs its agent only when `roadmap.implement.in_runner` is true, which only the pod of a runner Job sets, and the job makes its process unreadable to its children. The project passes no `allowed_commands`.
7. **Directories.** `write_file` does not create a directory. `FileSystem` has the tool `create_directory`.
8. **Streaming.** The harness drives the model with streamed requests. A `FunctionModel` in a test needs a `stream_function`.
9. **Base instructions.** `Coder` puts its own instructions before the `instructions` of the caller.
10. **Spent retries.** Since 0.65, `Coder` answers the call that spends the retries of a tool with the last error of the tool as a failed result, and the run goes on. A call with arguments that break the schema of the tool still ends the run when it spends the retries.
11. **Module names.** Since 0.69, `FileSystem` is in `pydantic_ai_harness.file_system`. The old module `pydantic_ai_harness.filesystem` gives a `HarnessDeprecationWarning`.
12. **`RequireVerification`.** It runs no check. It reads the shell commands of the agent: an edit is a `write_file` or `edit_file` call or a shell command that matches `edit_commands`, and a check is a command that matches `verification_commands` at the start of a step. A run that would end after an edit goes back to the model, up to `max_attempts` times (default 2), unless one check ran after the last edit and each recorded check passed. A run that still ends unverified emits `CompletionUnverifiedEvent`, which a `Hooks` listener reads. `exempt_paths` defaults to `*.md`, `*.mdx` and `*.rst`, so an agent that writes Markdown needs `exempt_paths=()`. A script run as `python3 <file>` matches no edit pattern. The stage agent uses it with the patterns of its three checks, and `publish` runs the checks again as the gate (#6705).

---

## 5. Common & Advanced Usage Examples

### A Coder agent on a checkout
```python
from pydantic_ai import Agent
from pydantic_ai.capabilities import LocalWorkspace
from pydantic_ai_harness.coder import Coder

agent = Agent(
    model,
    capabilities=[LocalWorkspace("/path/to/checkout"), Coder(repo_context=False, sub_agents=False)],
)
result = agent.run_sync("Write the failing test, then the code.")
```

### An allowlist for the shell
```python
from dataclasses import replace
from pydantic_ai_harness.shell import Shell

coder = Coder(sub_agents=False).visit_and_replace(
    lambda leaf: (
        replace(leaf, allowed_commands=["git", "uv"], denied_commands=[])
        if isinstance(leaf, Shell)
        else leaf
    )
)
```

---

## 6. Best Practices & Security Standards

1. **Pin the harness with pydantic-ai.** A mismatch makes the resolver move pydantic-ai.
2. **Bound every run.** Use `UsageLimits` for the requests and the tool calls of a run.
3. **Judge the result outside the model.** Run the checks of the project after the agent returns. Do not ask the model whether it is done.
4. **Give the run no credential.** `LocalWorkspace` passes only `PATH`, `HOME` and the locale, or the `env` that the caller gives, to a command. Run the agent in a checkout and an environment with no secret.
5. **Expect a plain `TimeoutError` from a file or shell tool.** `LocalWorkspace` of pydantic-ai 2.83.0 and 2.84.0 raises it when the host does not start a process in 5 s. The tools of `Coder` give each `WorkspaceError` to the model as a failed call, except `WorkspaceUnavailableError`, which ends the run. The plain `TimeoutError` also ends the run. `fail_timed_out_calls` in `roadmap/workspace_timeouts.py` changes it into a failed call (#11240).
