# Proposal: #8248

## Why

On 2026-12-03 the owner decided that an agent does each project step that a command can do, with a limit and a review (#8248). `SECURITY.md`, section "Agent Steps", is the one source of the rule (#8243). The prompts, the Service comments and the specs of the roadmap jobs still give such steps to a person:

- Refine puts the question of a `covers` verdict of the alternatives check to a person, and the item waits on a person (`src/devops_cli/roadmap/refine/refine.py`).
- The refine reply prompt gives a `person` question for "a secret, a repository setting or a host". A repository setting (`devops tf converge`, ADR 0046) and a homelab node (`devops infra`) are agent steps now.
- Service comments in `src/devops_cli/lang/en/messages.py` tell a person to split an item, remove an edge of a dependency cycle, edit a title, close a duplicate, plan milestones, set P0, decide a discard and comment `implement: retry`.

## What Changes

- The refine model decides the `covers` question with a review of options: a `decision` that compares at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` (2) options, 1 of them chosen, with at least 1 verified source. Any other answer is a job failure, which a later round tries again, up to 3 tries. No person waits on the question. A reply of a person still reaches the model.
- A Ready item whose round leaves the question open goes back to New, so the stage job takes no item with an open `covers` question.
- `CONST_ROADMAP_REFINE_RULES_SINCE` moves to 2026-12-03 16:00 UTC, so each old person wait on a `covers` question gets one new round.
- The `person` kind of the refine reply prompt names only the steps that `SECURITY.md` (Agent Steps) leaves to a person: a secret value that an agent would see, hardware, a release step and an edit of `config.yaml`.
- Each Service comment, prompt line and knowledge base line that gave a project step to a person names the agent, the command, a limit and the review in the words of `SECURITY.md` (Agent Steps).
- The inbox line of a covering tool names the decision of refine and asks no answer of a person.

## Capabilities

- `roadmap-refine/alternatives`: the `covers` question and the return of a Ready item to New.
- `roadmap-refine/proposal`: the `person` kind and its examples.
- `roadmap-pr-review`: the discard, the cap and the CI infrastructure wait go to an agent and a second agent.
- `roadmap-dependency-cycle`, `roadmap-intake-duplicates`, `roadmap-alternatives`, `roadmap-inbox`: the texts of the step that clears each wait.

## Impact

A New item with a `covers` check no longer waits on a person: it reaches Ready when the model decides the question with a review of options. A model that does not decide it makes the round a job failure, and after 3 tries the item shows in the inbox as a failed refine item. The change fits one pull request.

## Feasibility

`uv run pytest tests/roadmap/refine/test_roadmap_refine_covers_check.py` on the base fails the new tests: the request numbers the `covers` question only after a reply of a person, and `validate_proposal` marks it `(a person decides)`. `src/devops_cli/roadmap/refine/refine.py` already holds the review of options for a `decision` (`QuestionAnswer.options`, `DesignOption.chosen`), so the change reuses it.

## Existing Tool Considered

No tool applies: the change is the text and the wait rule of the roadmap jobs, which no outside tool holds.
