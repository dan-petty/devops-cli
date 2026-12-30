### Problem description

A pull request of the Service gets two reviews before its merge. A defect that both reviews miss needs a second pull request later. This task counts these repairs for one week and says what the reviews did not see. It comes back each week.

### Question

Which pull requests that merged with a clean verdict got a repair in the 7 days that end on the date in the title, and what did their reviews miss?

### How to work

- Read this repository only. This issue is public, so name no other repository.
- Find the repairs with `search_issues`: the word `fix`, state `merged`, and `since` and `until` for the period. One answer holds at most 30 items. When an answer is full, search one day at a time.
- Read each candidate and the issue that it closes. It is a repair when its text, its issue or the code shows that an earlier pull request brought the defect, and that pull request merged with the label `verdict/mergeable` in the 30 days before.
- A dependency update, a new wish and a defect from before the 30 days are no repairs.
- Then read the part "Reviews" of the earlier pull request.
- Read at most 40 candidates, the newest first. When you leave some out, give their number. A stated sample is a complete answer.
- Write **unknown** when the evidence is not sufficient. Do not guess.

### Acceptance criteria

- A line gives the pull requests that merged with `verdict/mergeable` in the period, the repairs found and the candidates read.
- A table has one row for each repair: the repair, the earlier pull request, the defect in at most 12 words, the place of the defect as `path:line`, and the text that proves the relation.
- Each row gives the reason of the miss: no test for this case, a test that cannot fail, a file outside the diff, a wrong statement in the plan, live behavior that no test shows, or unknown.
- The finding names the one check that finds the most of these defects, or says that the evidence supports none.
- At most one new issue is proposed, and only when no open issue asks for the same change. Search for it first.
