# Design

## Decisions
- The alert reads the waits and not the ratio. A window can be 95% full with no loss, and it can be full at each end of an hour. The lost seconds are what a person must act on.
- The limit is 900 seconds in one hour. An hour with no fault has less than 20 seconds, which are the state writes of each request.
- The first sample of a series that starts in the hour counts in full, as in the other rules of row pods. A pod can end after it sent its histogram one time, and `increase()` gives no value for it.
- The Service reads the window in a periodic step, and not at the scrape. A store that does not answer then delays no scrape.

## Rejected alternatives
- Remove the recorded ratio. The start page of dan-petty/homelab and the panel of the devops-cli dashboard read it.
- Compute the ratio from `devops_cli_github_requests_total`. That counter also holds requests that the window does not count, such as a gh command with the status `none` that got a 304 answer.
- Send the hold counter over OTLP. The histogram gives the count and the time of the waits already.
