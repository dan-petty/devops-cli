# Design

## Decisions
- The README links the owner of each rule and does not repeat the rule.
- The review output comes from a run on a public sample, with no model and no key. The README leaves out the lines with local paths.

## Rejected alternatives
- Show `--static-scan-only` in the README: rejected, because it prints no finding and keeps no session for `devops review findings`.
- Correct the Python example: rejected, because the project keeps no stable Python API before `1.0.0`.
- Edit `.github/labels.yml` by hand: rejected, because the next template update writes the old text again.
