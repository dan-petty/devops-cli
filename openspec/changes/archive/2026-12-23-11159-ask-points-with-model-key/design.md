# Design

## Decisions

- **The agent phase asks.** `ask_conflict_asked` confirms the conflict of the reply with the same function as `publish`, and asks the point. `validate_reply` asks nothing. A check in one process has the key and asks before it validates the reply.
- **A refused reply can give an answer.** Only `publish` makes the last check of a reply. So a reply that `publish` refuses can have a decision record and no recorded conflict. The count is small, and the answer stays valid for the item and the ADR.
- **The pod log is the one path to Loki.** `_INFO_EVENT_LOGGERS` stays as it is. An OTLP export beside the pod log would give each decision two times to the outcome fit.

## Rejected alternatives

- **The model key in `publish`**: ADR 0061 refuses it.
- **The reference step in `prepare`**: the step then loses the queries and the sources of the model reply, so its links change.
- **`read` and `judge` containers, as in `roadmap-refine`**: this is the correct form for the mode `on` of `brain.reference_relevance`. It adds 2 containers, their volumes, an admission check and the transfer of the links between phases. Build it only after a fit passes the fit bar (#10673).
