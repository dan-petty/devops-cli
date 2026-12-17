# Proposal: #10497

## Why
The readiness section of the weekly project review runs `devops repos onboard <repo> --plan` for each public repository. Row 9 read each rendered template file with its own request, and each request waits for its turn on the request ledger. In trace `413d012520e0d9869019e5544c69ac35` the 5 runs took 217 s of a 481 s review, and the review passed its limit.

## What Changes
Row 9 compares the rendered files with one recursive tree read of the commit. A file is unchanged when its git blob object ID matches. A path that a cut tree does not name is read as before.

## Capabilities
`repos-onboard/cli`: one added requirement. `repos-onboard/service`: one changed requirement.

## Impact
A plan of dan-petty/devops-cli sends 29 requests, not 50. The rows and their states do not change.

## Feasibility
Measured on 2026-12-17: one plan sent 50 requests, about 24 of them a read of one template file, and each waited about 0.6 s. `repos.onboard` spent 3.7 s of 47 s in a child process.

## Existing Tool Considered
The Git Trees API of GitHub and the blob object ID of git give the answer. No library is added. A run of the 5 plans at the same time was rejected: the processes of one identity share one request ledger, so they wait in one queue.
