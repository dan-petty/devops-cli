# Proposal: #10727

## Why
After #10722, the prompts that title an item still name only Conventional Commit types, so a part that needs no code is filed as a build item.

## What Changes
- The split, refine proposal and refine reply prompts name the title type `task`, its five scopes and when to use it.
- `type/task` stays out of the offer to the intake model, because the offer lowered the type match of build items from 19 to 17 of 25. The filer writes the `task(...)` title.
- A test keeps the `task` prefix in a retitle. A label case holds a build item that names a decision.
- docs/roadmap/intake.md states the filer rule.

## Capabilities
- Roadmap titles and prompts.

## Impact
A part that needs no code gets a `task(...)` title and the lanes skip it. Build items keep their type match.

## Feasibility
The prompts are text files; the retitle code keeps the head of a title already.

## Existing Tool Considered
No open tool covers the prompts of this project.
