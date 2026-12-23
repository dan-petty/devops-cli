# Design

## Decisions

- **The query is a field of `Reference`.** The link carries its query from the search to the log line. A documentation link and a recorded link have no query.
- **The query goes at the end of the line.** The Loki query `The reference step of` and a reader of the start of the line find old and new lines.
- **A documented procedure asks the questions again.** The steps use the resolver chain, `join` and `fit_point_cuts`.

## Rejected alternatives

- **A new command that asks the questions again**: a replay of 38 labelled links misses the fit bar (#10673), so a command has no user now. The steps in the document are enough for the next try.
- **The other inputs in the line**: the file, the repository facts and the title can be read again from GitHub.
- **A data store for the inputs**: Loki keeps the lines already.
