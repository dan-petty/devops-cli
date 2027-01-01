# Proposal: #12432

## Why
On 2026-12-11 the roadmap Service ran no job for just over 18 hours, and the critical alert of the outage opened no incident (#9468, #9469). The facts are in six issues and four pull requests. A reader cannot see in a few minutes what failed, what corrected it and what the correction does not cover (#12432).

## What Changes
- The new page `docs/postmortems/2026-12-11-silent-service-outage.md` gives the outage in the outline and the tables of a postmortem (`docs/guidelines/sre.md`, `docs/DESIGN.md` T10).
- `README.md` links the page. The menu of the docs site takes each file of `docs/postmortems/`.

The change adds one document and its link, so it has no spec delta.

## Capabilities
None.

## Impact
Only documents change. The change fits one pull request.

## Feasibility
Each fact was read on GitHub on 2027-01-01.

- Issue #9468 holds the cause, the times of the outage and the check after the repair.
- Issue #9469 holds the missing incident, the delivery of the alert and the approval of the design.
- Issues #9725 and #9772 show the incident step after the correction.
- Issue #12429 holds the test of 1 January 2027.

## Existing Tool Considered
None is necessary for a page of text. GitHub and the docs site draw the Mermaid diagram.
