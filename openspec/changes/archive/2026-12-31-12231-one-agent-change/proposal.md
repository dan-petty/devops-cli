# Proposal: #12231

## Why
The documents describe each step of an agent change, but no page follows one real change through all of them (#12231). A new reader cannot see in a few minutes how the checks work together.

## What Changes
- The new page `docs/ONE_AGENT_CHANGE.md` follows pull request #12061 from its issue to the live release. It tells why the reviews stopped the change two times, what corrected it, and what one example does not show.
- `README.md`, `docs/index.md` and `.nav.yml` link the page.

The change adds one document and its links, so it has no spec delta.

## Capabilities
None.

## Impact
Only documents and the menu of the docs site change. The change fits one pull request.

## Feasibility
Each fact was read on GitHub on 2026-12-30 and 2026-12-31.

- Issue #12054 holds the request, the count of the alerts, the corrections, the live check and the first plan after the release.
- Pull request #12061 holds the plan, three versions and six reviews. Two rounds of the reviews have the result "Needs fix", and the third has the result "Mergeable".
- A GitHub search gives 815 merged and 68 closed pull requests of the agent service from 2026-10-29 to 2026-12-30. The titles of 449 merged ones have the type `docs`.
- `docs/roadmap/jobs.md` gives the result of the trial of the reviews: 5.3 of 16 known blocking defects on 23 heads.

## Existing Tool Considered
None is necessary for a page of text. GitHub and the docs site draw the Mermaid diagram.
