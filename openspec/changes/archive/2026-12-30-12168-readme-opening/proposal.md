# Proposal: #12168

## Why
The README starts with a list of features (#12168). A new visitor cannot tell quickly what problem the tool solves, who maintains it or how a change is checked.

## What Changes
- The first paragraph of `README.md` gives the problem and the audience, and it links the document of each claim.
- One line below the status names the maintainer and links `https://danielpetty.com`.
- The section "How changes are checked" names the gates of a pull request, the sandbox of the review and who merges.

The change edits one document, so it has no spec delta.

## Capabilities
None.

## Impact
Only `README.md` changes. The change fits one pull request.

## Feasibility
Each claim was read in this repository on 2026-12-30.

- `pyproject.toml` has `fail_under = 85` for the coverage of the tree, and `CONTRIBUTING.md` names it in "Quality limits".
- `SECURITY.md` says that the sandbox executor is the default of the review commands and has no network.
- `docs/SDLC.md` names the machine merges: Renovate, the release pull requests and the onboarding of a repository. A person merges each other pull request outside homelab.

## Existing Tool Considered
None is necessary for a change of text. `rumdl` checks the form of the Markdown.
