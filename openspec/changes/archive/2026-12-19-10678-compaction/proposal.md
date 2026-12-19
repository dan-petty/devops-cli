# Proposal: #10678

## Why
A tool-using agent run took its tools at 75% of the task window and had to answer with its full history. A small window starved the run.

## What Changes
`investigate` adds a compaction capability to each run that has a window. A run compacts at 60% of the window and keeps its tools.

## Capabilities
- roadmap-investigation-compaction

## Impact
The runs `alternatives`, `refine`, `refine_review` and `consolidate` keep their tools in a small window. The model summarizes only when clearing tool results is not enough.

## Feasibility
The source shows `tool_stop` taking the tools and no compaction in `refine_investigation.py`. The test of this change fails before the change with the `window` limit.

## Existing Tool Considered
pydantic-ai-harness: `TieredCompaction` with `ClearToolResults` and `SummarizingCompaction`, and `CompactionThreshold` of pydantic-ai. No custom summarizer is built.
