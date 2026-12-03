# Design

## Decisions

- Each rewritten sentence links `SECURITY.md#agent-steps` for the review and the retry limit, so the words of the rule have one source.
- A decision record changes only by a Status History line, as `docs/adr/README.md` says. ADR 0026 holds 3 amendments, so the line has the form "Fact out of date". ADR 0046 is the rule for the root `tf/github/dan-petty`: ADR 0041 section 5 amends section 3 of ADR 0026, and ADR 0046 amends that section of ADR 0041.
- A sentence that describes what the code prints or waits for stays as it is. #8248 changes the code, its messages and its specs.

## Rejected alternatives

- A new decision record that amends the records: rejected, because the owner decision is in `SECURITY.md` and #8243, and a new record changes the index that another open pull request changes.
- Edit the help text of `devops roadmap intake` and `devops roadmap alternatives`: rejected, because a command text needs a spec delta, and #8248 changes the same texts.
