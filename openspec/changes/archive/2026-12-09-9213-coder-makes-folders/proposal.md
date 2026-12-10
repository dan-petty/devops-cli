# Proposal: The Coder prompts tell the agent to make a folder before a write

## Why
Issue #9213. The harness `write_file` of the `Coder` agent makes no parent folder: it raises `FileNotFoundError` with "Create the parent directory first." (`pydantic_ai_harness/file_system/_toolset.py`). The stage agent writes each spec file into a capability folder under `specs/` that does not exist yet, so the first write of each file fails. The model then makes the folder with `shell` and writes again. Each failure costs one retry turn and one shell turn. In the 7 days to 2026-12-09, 265.4 of 1,390.1 `write_file` calls of the stage row (19.1%) ended with `outcome="error"`, and the rate over the last day was 22%.

## What Changes
- Step 4 of `src/devops_cli/ai/tasks/roadmap_stage_coder.md` says that the file tools make no folder, and tells the agent to make a new folder with `mkdir -p` before a write in it. One shell call can make all the spec folders.
- The `## Rules` list of `src/devops_cli/ai/tasks/roadmap_implement.md` holds the same rule, because the implement agent uses the same `Coder`.
- A test reads both prompts. The snapshot of the stage prompt follows.

## Capabilities
No capability changes.

## Impact
The agent makes the folders in its first shell call and writes each file once. The stage row loses about one failed `write_file` turn and one retry turn for each new spec folder. After the release, `sum by (outcome) (increase(devops_cli_roadmap_tool_calls_total{tool="write_file",row="stage"}[1d]))` shows an error share well below the 19%.

## Feasibility
- The installed `pydantic-ai-harness` raises `Parent directory '<path>' does not exist. Create the parent directory first.` in `_toolset.py` (line 1183).
- `Coder` has no `create_directory` tool, and its docstring says that `shell` covers directory creation, so `mkdir -p` is the existing way.
- The prompts name no `mkdir` before this change (`grep -n mkdir src/devops_cli/ai/tasks/roadmap_*.md` finds nothing).

## Existing Tool Considered
The `shell` tool of the `Coder` with `mkdir -p` covers the need. A `create_directory` tool adds one tool schema to each request and does not stop the first failed write. A wrapper of `write_file` that makes parents is code for a one-line prompt fix.
