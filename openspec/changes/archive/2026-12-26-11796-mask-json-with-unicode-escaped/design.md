# Design: #11796

## Decisions

- **Decode the escape, do not add it to the patterns.** The decode of #11776 reads each JSON escape. The other solution gives each pattern a second form with `\u0022`. It adds about 150 lines, and it does not read a document of one writer inside the string of another writer.
