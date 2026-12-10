# Design

## Decisions

- The class is in the answer and not in a new text token: a message can change, and a class that depends on a token of a message breaks when the message changes. `refused_answer` sits beside `error_answer`.
- A refused answer keeps the outcome `error` and takes the class `refused`. The outcome `refused` means a stop by shell policy, and an alert counts both, so the alert is the same.
- The label `source` is on a refused call only, with two values, so the series set stays small. The URLs of comments stay refused, and the counter gives the data to decide later.
- Each trusted tool offers the URL that it returns: the URL enters the allow list after a trusted tool returned it, so the list stays small.

## Rejected alternatives

- Allow every URL of the item text and of its comments: a comment URL is untrusted input, and the `source` label needs the refused counts.
- A second counter for the refused sources: one label holds the data.
- Let `fetch_page` fetch any https URL: it bypasses the egress and SSRF guard.
