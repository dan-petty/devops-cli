# Design: #11288

## Decisions

### The classifier reads the body that the session sends
`SessionGitHubAPI._request` has the body of each request. `pace_request` gives it to `describe_session_request`, which reads the keys `query` and `operationName`. One reader (`_body_params`) then serves the session and `gh api --input`.

Rejected: a flag at each GraphQL call that says "this is a read". A call that misses the flag, or that has a wrong one, sends a write with no pacing.

### An unreadable body stays a write
A false write costs one interval. A false read sends an unpaced write toward the secondary limit of GitHub. The rule of `request_classifier.py` thus stays the same for a body that is no JSON object, has no document, or holds two operations and no name.

## Risks / Trade-offs

- [Queries now go out without the pause between two writes] → They still wait for the hourly window of all requests and for the quota pace of the resource `graphql`, as each other read does.
