# Proposal: #10358

## Why

The text checks of a stage plan from #10331 guessed from prose (#10358). They returned or refused valid plans, and they passed some plans that they are to refuse.

## What Changes

- The false-premise check reads one verdict line, `Premise verdict: holds` or `Premise verdict: false`, in the Feasibility section. Only `false` returns the item. A proposal with no verdict line, or with another value, is refused.
- The citation check reads only the numbers of a dependency claim or a tracker claim. Another citation is history.
- The task of the next run of a refused plan holds its findings.
- The cause check refuses `unknown`, `n/a` and `none`, bold or not.
- The sample check does not count a test fixture or a section of rejected alternatives as a parser. A sample source is a schema link or a capture command of the parsed tool.
- The stage prompt says that a change with only a proposal sets `skip_specs: true`.

## Capabilities

- `roadmap-stage/phases`: the text checks of a plan and the task of the agent.

## Impact

- `publish` of the stage job makes one GitHub read for each claimed number, and none for another citation.
- A plan with no verdict line costs one more plan run.

## Feasibility

**Premise verdict:** holds

- A replay over the 2972 change folders of this repository confirmed the premise: the citation and sample checks of `main` matched lines that claim nothing.
- `openspec validate` 2.4.1 fails a change with only a proposal under `--strict`, and passes it with `skip_specs: true`, with one INFO line that `stage_validate` accepts.

## Existing Tool Considered

`markdown-it-py`, a dependency of the project, and `section_text` of `roadmap/step_files.py` give the paragraphs and the sections of a plan. No open tool judges whether a sentence of a plan is a dependency claim.
