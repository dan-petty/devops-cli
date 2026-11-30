# Proposal: #7925

## Why
The row `redeliver` halted the roadmap Service on 2026-11-30 (#7925). It signed one App JWT for a whole round, and the session paces each write, so the round outlived the JWT. GitHub answered HTTP 401, which the Service reads as a refused identity. The row also ran for each repository of `service.repos`, but the deliveries belong to the App, so 9 repositories asked for each redelivery 9 times.

## What Changes
- The `redeliver` row asks GitHub only in the round of the first repository of `service.repos`. The row of each other repository sends nothing. With no `service.repos`, the row of the given repository asks.
- That repository keeps `redeliver.json` at its present path, so the cursor and the pending guids of an earlier release carry over with no manual step.
- Each attempt, and each resend, signs its App JWT after its wait. The `token` of `GitHubSession.rest()` is now a function that gives the token, in place of a string.
- A refused attempt does not end the others. The row asks for each other delivery, then fails with the first refusal. A refused identity (HTTP 401 or a suspension) and a rate limit end the round at once.

## Capabilities

### Modified Capabilities
- `roadmap-service-webhooks`: One redelivery round for each App, a valid App JWT on each attempt, and a round that goes on after one refused attempt.

## Impact
- A round sends one ninth of the requests with 9 repositories.
- The `redeliver.json` file of each other repository stays on the volume, and no code reads it.
- A repository with no open work polls at `service.poll_interval_idle_seconds`. While the first repository has no open work, the row can wait that long in place of 7 minutes.
- The request cap and the page limit of the row stay open in #7920. The class of a 403 rate limit is #7911. #7911 changes the same module, so the pull request that merges second can need a rebase.
- The change deletes the one JWT of a round and the string form of the token override. It fits one pull request.

## Feasibility
Confirmed on the running Service on 2026-11-30 UTC. In Tempo, 8 spans `service.row redeliver` started at 19:09:20 and one at 19:10:18, and each ended with an error 600 s to 618 s later. Prometheus `devops_cli_github_requests_total{row="redeliver"}` counted 9 GET with status 200, 110 POST with status 202 and 9 POST with status 401. gidgethub 6.0.0 `apps.get_jwt` sets `iat` 60 s before now and `exp` 600 s after `iat`. A test with the fake GitHub API gave the same HTTP 401 before the change.

## Existing Tool Considered
gidgethub (in use) signs the JWT and frames each request. It has no renewal of an App JWT and no redelivery loop. The change adds no tool and builds no new mechanism: it calls the present signer later.
