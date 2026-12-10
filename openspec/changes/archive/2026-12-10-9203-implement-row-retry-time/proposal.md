# Proposal: #9203

## Why
The spec of the `implement` row says a suspended row waits until the hour ends. The change of #9203 removes the hour from the input of a round, so the row waits for its retry time.

## What Changes
- The requirement "A round of another lane that has not ended does not delay the implement row" says that a suspended row stays suspended until its retry time.
- The scenario "A suspended row runs again in a later hour" says that the row runs again in a poll round after its retry time.

## Capabilities
- Modified: `roadmap-implement-job/runner-job`.

## Impact
Text only. The code change is in the first archived change of #9203.

## Feasibility
`git grep -niE "later hour|until the hour"` finds this text in the runner-job spec only.

## Existing Tool Considered
None applies: this is a spec text edit.
