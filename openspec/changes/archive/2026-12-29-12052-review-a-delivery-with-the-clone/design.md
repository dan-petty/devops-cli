# Design

## The trial

The trial used 23 heads of merged Service pull requests. Later repairs or tests prove 16 blocking defects on 10 of these heads. Each finding was judged by reading or running the code, with no name of the variant. The model was the one of the task `ai.tasks.review_defects`. The numbers are means of the runs for all 23 heads.

| Reviewer of defects | Defects found (of 16) | Heads with a found defect (of 10) | Small | False | Cost for each head | Median time |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Before: the diff, one call | 1.7 | 1.5 | 5.8 | 1.7 | $0.009 | 140 s |
| The diff, "report each defect" | 2.3 | 2.3 | - | - | $0.007 | 171 s |
| Read tools, old prompt | 3.5 | 3.5 | 4.5 | 1.0 | $0.046 | 261 s |
| Read tools and a sandbox for tests | 4.0 | 3.5 | - | - | $0.052 | 632 s |
| Read tools and "report each defect", one run | 4.0 | 4.0 | 9.7 | 2.0 | $0.044 | 248 s |
| The same, two runs | 5.3 | 5.3 | 15.3 | 4.0 | $0.089 | 496 s |
| The same, three runs | 6.0 | 6.0 | 20 | 6 | $0.133 | 744 s |

No variant found 8 of the 16 defects. So a clean review is not proof, and this change does not replace the check of new tests (#12056).

## Decisions

- **Two runs for the reviewer of defects.** Two runs find about three times the defects of the old call. The third run adds 0.7 defects for $0.044 more.
- **The two runs are one reviewer.** Two reviews are posted, as before, so the readers of the verdict file, the labels and the grades do not change. `_joined` takes the strongest verdict. The evidence takes turns between the runs, so the limit of 10 places cuts the last places of each run and not one full run. A discard with no place in the diff counts as needs fix before the join. Without this rule it would use a place of the other run and close the pull request.
- **The confirm run also decides a delivery.** It protects against false statements, mostly those of the reviewer of the issue, which reads the diff only. On the statements of two variants that read the diff, it kept 44 of 46 blocking statements and dropped 33 of 44 false and 72 of 136 small ones. The two lost statements name one defect, a behavior that the specification of that pull request asked for. On the statements of two runs with read tools, it kept 30 of 30 blocking statements, and dropped 2 of 8 false and 15 of 54 small ones, for $0.011 and 69 seconds.
- **A prompt of its own for the confirm run of a delivery.** The prompt for a plan asks whether the built plan would fail. The prompt for a delivery asks for the path from a real input to the wrong result.
- **The runs go one after the other.** The Job has time for them, and the run count and the spend of the Job use one context.
- **The limits are those of the runs of a plan.** 17 of 69 runs of the trial used all requests or tool calls, and each of them still gave its reply. The two constants get a name with no `PLAN` in it.

## Rejected alternatives

- **Change only the prompt.** It finds 2.3 of 16 defects, because the reviewer still cannot read a caller.
- **Give the reviewer a sandbox that runs tests.** One run finds as many defects as one run with read tools, needs 632 seconds, and needs a container that runs code of a pull request.
- **Give the reviewer of the issue read tools too.** The trial did not measure it. The confirm run already reads the clone for its statements.
- **No confirm run for a delivery.** The reviewer of the issue still reads the diff only, and three of four false statements of such a reviewer stop here.
- **A larger model.** Claude Sonnet 5.6 found fewer defects as reviewer (5 and not 10 of 32 over the runs) for about 16 times the cost.

## Risks

- **More rounds for small defects.** The two runs report more small defects, and the confirm run keeps 39 of 54. In the trial, 11 of 23 heads asked for a fix after the confirm run, and 6 of them had a known blocking defect. The rounds of the Service pull requests in the 7 days after the release show whether this is a problem.
- **A failed run gives no review.** One more run can fail. The watch row starts a failed review again, at most three times for one head, as before.
