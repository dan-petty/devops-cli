### Problem description

A pull request of the Service can need more than one review round. Each extra round costs a fix job, a run of the checks and two reviews. This task counts the extra rounds of one week and gives their causes. It comes back each week, so the numbers of two weeks can be compared.

### Question

Why did pull requests of the Service need a second or later review round in the 7 days that end on the date in the title?

### How to work

- Read this repository only. This issue is public, so name no other repository.
- Find the pull requests with `search_issues`: state `merged`, label `verdict/mergeable`, and `since` and `until` for the period. One answer holds at most 30 items. When an answer is full, search one day at a time.
- Read the part "Reviews" of each pull request with `read_pull_request`. One round is the pair "Review 1 of 2" and "Review 2 of 2" on one head. A plan and its code have different heads: count their rounds apart.
- Read at most 40 pull requests, the newest first. When you leave some out, give their number. A stated sample is a complete answer.
- Give each finding of round 2 or later one cause:
  - **missed**: the head of the round before had the defect, and its reviews did not name it.
  - **new**: the fix of the round before added the defect.
  - **not fixed**: the fix did not correct a finding of the round before, or corrected a part.
  - **false**: the code did not have the defect.
  - **unknown**: the evidence is not sufficient. Do not guess.

### Acceptance criteria

- A table gives the pull requests read, those with one round, those with two rounds and those with three or more.
- A table has one row for each finding of round 2 or later: pull request, round, finding in at most 12 words, cause, and the review text or `path:line` that proves the cause.
- A line gives the count of each cause.
- The finding names the one change that removes the most extra rounds, or says that the evidence supports none.
- At most one new issue is proposed, and only when no open issue asks for the same change. Search for it first.
