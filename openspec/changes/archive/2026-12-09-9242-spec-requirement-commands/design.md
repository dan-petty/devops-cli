# Design

## Decisions

- The check reads every line and not only the requirement text: the audit found stale commands in headings and in the purpose as well.
- The mark `*(example)*` is the only escape, as in the path check. A line that names a removed command as a refused input keeps its meaning and its proof.
- A requirement that describes removed behavior is removed, and no line is reworded to fit the code: the specs say what the code does today, and the tests hold the proof.
- The checker names tokens, so it cannot tell that a requirement is stale when the command still exists. Verifiers read the code for each rewording: a paginated `devops gh api` read still resolves, but the page walk is gone, so the requirement is removed.

## Rejected alternatives

- Keep the check on the step lines only: the 41 findings show that the requirement lines drift as fast as the scenarios.
- Mark every finding: a mark hides a stale requirement. Only a command that a line names as removed or refused on purpose gets the mark.
