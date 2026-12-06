# 8475: File deferred split bodies with their line breaks

## Why

Refine files each deferred part through intake using the model reply's free-text `body` field, so dropped or mangled line breaks collapse split issues into single headings or paragraphs. Replacing `body` with structured `problem`, `why_deferred`, and `acceptance_criteria` fields renders the headings and line breaks deterministically in code.

## What Changes

- Replace `DeferredPart.body` in `src/devops_cli/roadmap/refine/refine.py` with `problem`, `why_deferred`, and `acceptance_criteria`, and render `Split from #<issue>.`, `## Problem`, `## Why deferred`, and `## Acceptance criteria` with `- ` criterion lines in `_deferral_candidate` via `_deferral_body`.
- Update `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`, `docs/roadmap/refine.md`, and `openspec/specs/roadmap-refine/deferred-parts/spec.md`.
- Update deferred-part tests in `tests/roadmap/refine/test_roadmap_refine_deferred.py` and `tests/roadmap/refine/test_roadmap_refine_event_comment.py`.
