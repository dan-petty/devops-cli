# Design

## Decisions

- **Only a trusted account has a title.** `title_dependencies` leaves out an Item whose author `is_trusted` refuses, before it looks for the open one. So the result with the issues of outside accounts is equal to the result without them, for each number, order and state of the copies. `test_a_copy_of_an_outside_account_never_changes_what_a_title_names` compares the two.
- **The callers stay as they are.** Some callers give each Item and some give the open Items. A title names an open trusted issue in the two reads. When no open trusted issue has the title, the first read gives a closed issue or none, and the second gives none, and a closed issue holds nothing back (`open_blockers` in `src/devops_cli/roadmap/dependencies.py`). `test_an_outside_account_that_takes_the_title_of_a_blocker_changes_no_wait` compares the two reads.
- **One definition of a trusted account.** The rule calls `is_trusted`, as each job does for its items. When `service.github_app.slug` is unset, an issue of the Service App has no title here, as no job takes its items then (`roadmap-author-trust`).

## Rejected alternatives

- **The issue of an outside account when no trusted issue has the title.** A person or the retitle job can rename the blocker. The old title then has no trusted issue, and an outside account that takes it holds back the item: the case `renamed-blocker` of the test above gives a wait on the copy with this alternative. Refine already asks for `#<number>` when a title names no issue, so a person can still name the issue of an outside account.
- **Each Item, open and closed, for each caller.** With a fallback to the copy, a closed blocker must be in the read, so `_open_blockers_read`, the 4 graphs of refine, the metrics and the tracker reads would read each closed issue. `open_items` reads the open issues only, so that its cost does not grow with the closed ones (`src/devops_cli/roadmap/stores/store.py`, #2915). With the rule above, the closed issues change no wait.
- **A filter in each caller.** Six calls of `title_dependencies` and nine of `DependencyGraph.of` read the titles (`git grep` in `src/`), and a call with no filter would have the defect again.
