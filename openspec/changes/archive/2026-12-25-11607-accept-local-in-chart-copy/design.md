# Design: #11607

## Decisions
1. **One path, for one rule.** The global `[allowlist]` would turn off each rule for the file. The allowlist of the rule leaves the secret rules and the rule `device-path` on.
2. **The file and not the folder `assets/`.** The bundle `ui/devops-ui.iife.js` holds code of this repository, so a host name can get into it.

## Rejected alternatives
- **An expression that ends before a bracket.** Rejected: the rule would then miss a host name before a bracket in a document.
- **`.gitleaksignore` with the fingerprint of the finding.** Rejected: the fingerprint holds the commit and the line, and each update of Chart.js changes both.
