# Design: #8248

## Decisions

- **The refine model decides the `covers` question.** The question joins the numbered questions of each request, also with no reply of a person. Only a `decision` with at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` options, exactly 1 chosen, and 1 verified source closes it (`_reviews_options`). This is the review before the step of `SECURITY.md` (Agent Steps): 2 options against a named source, with the choice and the source written in the refine section.
- **A failed review is a job failure, not a person wait.** The round records `retry`, and a later round tries again, up to `CONST_ROADMAP_REFINE_MAX_TRIES` (3) tries. At the limit the item shows in the inbox as a failed refine item. This is the failure rule of `SECURITY.md` (Agent Steps): stop, record the evidence, and retry a limited count.
- **A Ready item with an open `covers` question goes back to New.** A job failure writes only the record. Without this rule, a Ready item that a new covering tool selects would stay Ready, and the stage job would plan it with the question open.
- **The rules version moves.** `CONST_ROADMAP_REFINE_RULES_SINCE` gives each old person wait on a `covers` question one new round under the new rule.
- **Each changed text names the agent, the command, a limit and the review.** The words come from `SECURITY.md` (Agent Steps), so the same step has the same words in each comment.

## Rejected alternatives

- **Keep the person wait and add an agent comment.** It keeps the person in the loop for a project step, which the owner decision of 2026-12-03 removes.
- **Ask the refine review (`refine_judge`) to check each `covers` decision.** The review runs only for items of a bot. A second model call on each item costs more than the check of the form of the decision, which is deterministic.
- **Remove the alternatives class of the inbox.** The class still shows the New items that hold a decided covering tool, so an agent can read the decision. A removal changes the inbox for no gain.
