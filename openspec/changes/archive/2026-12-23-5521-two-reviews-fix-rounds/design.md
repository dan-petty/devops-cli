# Design

## Decisions

- **Two model calls in one Job.** The agent phase of the review Job makes both calls, one after the other. The request of each reviewer holds the case and nothing about the other (`review_judge.review_request`). One Job for each head keeps the Job name, the cap and the record as they are.
- **The strongest verdict wins.** `combined_judgement` gives the pull request the strongest verdict of the two, so one defect holds it.
- **The fix-checks Job repairs the findings.** The unit has the check name `roadmap review`. It uses the clone, the agent, the lease and the push of the fix-checks Job, and `publish` reads the state of GitHub again.
- **The findings come from GitHub.** The fix phase reads the reviews of its own login on the judged head, so a comment of another person never becomes a task of the agent.
- **One state module.** `review_next` in `steps/review_state.py` says what a green head needs next: its reviews, a fix, the ready mark, a stop or nothing. The watch row acts on that one answer, so no two rules can disagree about a head.
- **A head is judged when the record and a label say so.** The step writes the label, then the record, then the ready mark. A write that fails between them gives new reviews or a later ready mark, and not a draft that no actor takes.
- **The cap ends the fixes and not the reviews.** The last fix can pass, so its head gets reviews too.
- **A head stops its item once.** A return or a retry of a person stays, because the row does not stop the item again for a head that it stopped.
- **A review Job can fail.** The gate depends on the verdict, so the row starts at most three Jobs for a head and then stops the item.
- **Only failed rounds count.** A new head after a clean review, such as an update from the base branch, spends no round.
- **An agent can overrule a finding.** `verdict/mergeable` in place of the other verdict label on a judged head lets the row mark it ready. After a stop, the agent also runs `devops pr ready`, because the row leaves the pull request of a stopped item alone.
- **Claimed pull requests keep their path.** The step refuses a pull request with an owner label, so the gate does not hold it.

## Rejected alternatives

- **Keep the reviews in shadow until a precision measure.** The owner decided on 2026-12-23 to post the reviews and to act on them.
- **An APPROVE review.** GitHub refuses the approval of a pull request by its author, and the App is the author. A person merges.
- **A new Job for the fix of the findings.** It would copy the clone, the claim check, the lease and the push of `steps/fix_checks_phases.py` (802 lines).
- **The local model `qwen3.8:27b` for the reviewer of defects.** On 14 past changes with a known defect it named none, and DeepSeek named 6. The two reviewers have the same model and different prompts.
- **Two Jobs, one for each reviewer.** Two Jobs need a third step that joins the results, and a second Job name, while the two calls already share no text.
- **Repair the rule on the text of a criterion.** 7 of 8 verdicts that were read refused a delivery for its words. A rule cannot decide whether other words mean the same.
