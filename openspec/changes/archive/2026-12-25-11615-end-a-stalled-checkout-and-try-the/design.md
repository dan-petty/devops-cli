# Design

## Context

`actions/checkout` runs each git command with the environment of the workflow (`execGit` in its `src/git-command-manager.ts`) and tries a failed fetch again, three tries in all. A fetch that hangs does not fail, so there is no second try.

## Decisions

- **Settings of git.** `GIT_HTTP_LOW_SPEED_LIMIT` and `GIT_HTTP_LOW_SPEED_TIME` end an HTTP transfer that is too slow for too long. A local git server that sends no answer to the first `fetch` command shows it: without the variables, the fetch waits until the server ends the connection. With them, it fails after 31 s with exit status 128, and the second fetch passes.
- **30 seconds.** The longest usual checkout step took 20 s in all. 30 s with almost no data is therefore no usual fetch. A hung fetch and a second try take about one minute, and the shortest job limit in `ci.yml` is 5 minutes.
- **1000 bytes a second.** The limit must be more than the small packets that a server sends to keep the connection open.
- **The top-level `env`.** One place for all the jobs of a workflow, so a new job gets the values too.
- **No `git fetch` in a step.** The two steps that had one ran it after a checkout with `fetch-depth: 0`, which had fetched `origin/main` some seconds before. A second try in each step is more code for a fetch that no step needs.

## Rejected alternatives

- **A time limit for the checkout step.** `timeout-minutes` of a step ends the step and fails the job. There is no second try.
- **`git config` in a step before the checkout.** Each job then needs one more step.
- **A variable in the shared runner image.** The jobs run on runners of GitHub, and only some of them use an image of the owner.
- **Only a new try of a cancelled check by the Service.** #11599 asks for this. It repairs the result, and each such try runs all the steps of the job again.

## Risks

- A server that needs more than 30 s to prepare a pack sends almost no data in that time, and git ends the fetch. No checkout step in the sample came near this: 615 of 618 steps took 20 s or less in all.
