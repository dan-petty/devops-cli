# Proposal: The messages name the retitle step as it runs

## Why

Issue #9243. `devops roadmap retitle` was removed, and `devops roadmap retitle --help` prints the usage of `devops roadmap` and no command. The retitle job runs as `devops roadmap step retitle`. Three messages that the stage job and refine write for a person still told the person to run the removed command: `title_type_next_correction`, `title_type_next_comment` and `stage_left_title_long`. A person cannot run what the message names. The check of the spec scenarios (#9189) found it, and marked the quoted span in `roadmap-retitle/spec.md` as a fragment until this change.

## What Changes

- The three messages, and the comments and docstrings that name the command, name `devops roadmap step retitle`. The tests that quote the messages follow.
- A new test reads every string of `MESSAGES`, resolves each `devops` command in a code span against the command tree, and fails when one does not resolve. On main the scan gives 3 findings in 2872 strings, the three messages above.
- The requirement "The stage reason names the unlisted title type" of `roadmap-retitle` names the step command, its scenario "A type with no correction" says that the step marks the title as a fault, and the mark at that scenario is gone. The scenarios that prove the removal of `devops roadmap retitle` keep their marks.
- The messages say what the step does: `devops roadmap step retitle` marks the title as a fault (`retitle.fault`), and `intake` writes the corrected or shortened title. The step makes no model call and posts no comment (`src/devops_cli/roadmap/steps/retitle.py`).
- Not in this change: the messages `retitle_comment_*` and `retitle_source_*` and the requirement "The retitle comment omits the After line" describe comments that no code posts now. #9251 names them.
- The value of `CONST_ROADMAP_RETITLE_COMMENT_MARKER` stays `<!-- devops roadmap retitle -->`. Comments that older releases posted hold it, and a changed value would no longer find them.

## Capabilities

- Modified: `roadmap-retitle`.

## Impact

A person who reads the report line of a stage Job, or the reason of a refine round, reads a command that exists. No behavior of a job changes.

## Feasibility

On main at bb7041bf0, `uv run devops roadmap retitle --help` prints no command, `uv run devops roadmap step retitle --help` prints the usage of the step, and the scan of `MESSAGES` with `resolve_devops_argv` gives the 3 findings.

## Existing Tool Considered

Reuse `collect_markdown_argv_references` and `resolve_devops_argv` of the docs check. No outside tool resolves a command in a message against the Typer tree. The change deletes no internal code.
