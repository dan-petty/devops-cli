# Design

## Decisions

- **Correct the texts, keep the behavior.** The wait does what #11560 asks. A fake gateway that answers 429 to each request shows the limits: one batch gets ten requests in 491 s, five for each of its two attempts, and the pass exits 75.
- **Five batches in the test.** 160 files of one chunk give five batches of 32. The first one embeds and three fail, so the fifth one shows whether the run stops: 7 requests with the stop and 9 without it.
- **The command in the test of the index.** The old test compared the engines that a function returns. A wait added in the command passed it. The new test runs the command.

## Rejected alternatives

- **One retry layer for a 429.** The indexer tries each batch twice, and the transport waits in each try. One layer is simpler, but it changes the behavior of a wait that works. No result so far needs it.
