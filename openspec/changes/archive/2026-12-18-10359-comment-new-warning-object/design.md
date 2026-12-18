# Design

## Decisions
The object of a warning alert is its allowlisted labels except `alertname`, `severity`, `namespace` and `node`, which the class key holds. The job keeps one issue for each class key (option 1 of the issue). The body of the open ticket names an object as `'key': 'value'`, so an object that the body names gets no comment. The event comment has the facts `class_key` and `object`, with no episode, so a new episode of a known object gets no comment.

## Rejected alternatives
A finer class key with the object labels: rejected, a burst of failed Jobs would open many issues.
