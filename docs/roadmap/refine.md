# The refine job

`devops roadmap refine` refines roadmap items to Ready. It is step 2 of [the roadmap workflow](../ROADMAP_WORKFLOW.md). The command help gives a summary only. This page gives the rest. The rules that a test checks are in the specs named at the end of this page.

## What refine writes

Refine uses the code and the documents of the repository. For an item it writes a proposed design, tasks and acceptance criteria. When the item is whole, it sets the Status to Ready.

The context of a round holds the rules of the repository first. It reads the `AGENTS.md` of the item's commit, and not the working tree, under the heading `Rules of the repository (AGENTS.md)`. A rules section holds at most `CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens. A commit with no `AGENTS.md` gives one section of the generic rules of the kit under the heading `Generic rules of the kit (no AGENTS.md)`. The generic rules name only the toolchain that the checkout detects, so a checkout with no Python manifest gets no line that says Python. After the rules, the context holds `CONTEXT.md` and an index of the ADRs in force, not their text. The model reads an ADR in full with `read_file` ([roadmap-refine/context](../../openspec/specs/roadmap-refine/context/spec.md)). The cut of the caller takes the end of the context first, so the rules stay when the budget is small.

An item that refine cannot set to Ready gets a next step. The step is one of these:

- The questions that a person answers.
- The split that an agent makes.
- The open items that this item waits on.
- A date window (`date`, `refine.wait_until`): when a suspected block names a known UTC end time (`wait_until`), refine waits until that time without asking a person, shows the end time in `devops roadmap explain`, wakes the item when `now >= refine.wait_until` (or earlier on a reply, a body edit, a cited file change or a rule change), and wakes `due_jobs` at `refine.wait_until`.
- A dependency cycle (`person`): an agent removes one edge of the cycle so that its items do not wait on each other (#6449). It compares the edges of the cycle against the bodies of the items, removes 1 edge for each cycle, and a second agent checks that the next round ends the wait ([Agent Steps](../../SECURITY.md#agent-steps)).

The section `Proposed design` of the body holds the whole result of a round: the design, the open questions (`Open questions`), the split (`Fit`), the suspected block, the dependencies, the files whose change ends a wait (`Watched files`, sorted) and the new issues of deferred parts (`Moved to new items`). The labels hold the Status, and the `checked-at` line of the section holds the commit. A section that does not hash as `refine.section_hash` is input for the next round: refine reads it with the body, plans the item again, writes a new section and records its hash (#8478). A round that finds the section changed after its read writes nothing, and the next round takes the item with the section of the person.

The comment of refine is one event line. It names the next step and the parts of the section that hold it, for example `Next step: the open items close, or a person replies in a comment or edits the body. See Dependencies in the section Proposed design of the body.` It holds no line of the section, no commit and no Status sentence (#6196). Refine posts it only when the result changed since the round before: the next step, the section without its `checked-at` line, or the item that holds the owner-question frame. A round that files a deferred part also posts it. Every written non-failed round records the time at which it read the comments (`refine.read_at`, #6371) and writes no `refine.repeated_at`.

A proposal that names an open issue as a dependency is not whole. Only an open dependency outside a cycle makes the item wait on those open issues (`blocked`): when a dependency leads back to the item, refine sets the `person` cycle step from the dependencies of the new proposal and the open blockers of the round (#6515). A `person` wait whose recorded cycle no longer exists in the current bodies and records of the open items ends in the next round. Refine does not set a dependent or cycled item to Ready, and a Ready item goes back to New. A closed dependency holds nothing back.

One rule decides which open dependency holds an item back, for refine, stage, implement and the cycle check (`open_blockers` of `src/devops_cli/roadmap/dependencies.py`, #6450). No job closes a tracker: it closes after its sub-issues. So the parent tracker of the item, and each tracker above the parent, is no blocker. Another open tracker holds the item back with its open sub-issues: the item waits on them and not on the tracker, a sub-issue that is a tracker gives its own open sub-issues, and a tracker with no open sub-issue holds nothing back. The issue listing gives the parent of each issue, so the rule sends no request for each item. Refine reads the whole listing for these links only when a dependency is an open tracker, so a closed parent between the item and a tracker above it breaks no chain, as in the stage job. The hold issue #6521 has no sub-issue and no label `type/epic`, so it is no tracker, and it holds the item back. A recorded wait follows the same rule: a recorded parent tracker ends the wait in the next round, and a recorded tracker gives the wait its open sub-issues. The Dependencies part of the section still names the tracker that the proposal names.

The Dependencies section of the body names an issue as `#N` or by its quoted title, such as `- "feat(roadmap): run each refine item in its own pod".`. The section ends at the next heading of the same or a higher level, or at the start or the end marker of a job block (`devops-roadmap-refine` or `devops-roadmap-alternatives`), whichever comes first. So the Lacks list of an alternatives block after the section names no blocker. A heading inside a job block still starts a section: when the body has no Dependencies section of a person, the Dependencies part of the refine block names the blockers, up to the end marker of the block (#6613). A marker in a code span ends no section. Each `#N` of the section names a blocker, also in prose, such as `- #N`, `#5134, #5135`, `Merge first: #N`, `Depends on #N`, `#N (merged first).` or `Open the pull request after the pull request of #N merges.`. A missed blocker lets a job take an item while its blocker is open, so the rule keeps a `#N` unless the text says that it names a link (#6451):

- A block (a paragraph or the text of a list item) that starts with `None` or `No`, such as `None. #N uses these records.`, names no blocker.
- A `#N` after a link word of its sentence names no blocker: a parent (`Part of #N`), a child (`Child 2 of #N`), a tracker (`Tracker: #N`), a related issue (`Related: #N, #M`), the source line of intake (`Source: #N`) and the issue of an owner decision (`owner decision 4 in #N`). `Merge first: #4835, child 8 of #4833.` names #4835 and not #4833.
- A sentence with a reverse phrase names no blocker, in any case: `#N needs this item`, `#N waits for this item`, `#N depends on this item`, `#N is blocked by this item`, `#N comes after this item`, `This item blocks #N`, `#N is the parent tracker`, `It does not wait for #N` and `#N is not a dependency`. A sentence ends at `.`, `;`, `!` or `?` and at the end of a line, outside parentheses, so `#4550 puts the catalog first. #4691 needs this item.` names only #4550.
- A block that names an issue that merges in either order (`No merge order`, `Rebase before the second of the two merges`) names no blocker.
- A `#N` in parentheses with other words is a note and names no blocker, and `(#N)` alone names one. So the hold line `- #6521 (hold: ... of #6519)` names the hold issue #6521 and not the tracker #6519.

The narrower rule, the end of the section at the marker of a job block (#6613), the cycle check on the new proposal and the end of a stale cycle wait (#6515) remove false dependencies and stale waits, post-merge merge steps convert to `Pending a person after the merge`, and post-release live proofs convert to `Pending an agent after the release` rather than holding items on `person` (#6445, #8455). They set the current rules version (`CONST_ROADMAP_REFINE_RULES_SINCE`, `2026-12-07T17:50:00+00:00`, #8934). An item that waits on a person or on an open blocker under the older rule, such as an item in a dependency cycle or blocked by a false dependency, gets one new look under the current rule (#4795, #6523). An item that older rules left at the step `failed` gets one new round too (#8185). If a real dependency remains open under the current rule, the item stays blocked.

Refine adds each issue that the body names by title to the dependencies of the proposal: the one open item with that exact title, else the one closed item with it. Quoted text that is no Conventional Commit title names no issue, and a list item that names `#N` names its issue by the number. An issue of another repository in the Dependencies section names no blocker (`body_dependencies` and `GitHubRoadmapStore.blocked_by` count own-repository blockers only).

Refine looks at the item again after a reply, a body edit, or the close of those open items. It also looks again after a commit on the default branch that changes a file that the block cites. The report groups every item by its next step.

Refine writes the new body, the job record and the Status of an item with one request. The comment follows as a separate request. A stop after the write leaves the new body and its marks together.

The store posts no comment of a roadmap job that repeats a recent comment of the same job (#4793). Before it posts, it reads the comments of the item. It refuses the comment when the job's comments after the last comment of a person or of another job hold the same text, made less than 7 days ago. The text compares with its commits, image digests and run IDs left out, so a new look that finds the same next step at a new commit posts nothing. The hash of the question of an owner-question frame is no such identifier: two frames of two questions are no repeat. Each refusal adds 1 to `devops_cli_roadmap_comment_repeats_refused_total` under the `row` of the job.

The wait starts at `refine.read_at`, falling back to refine's last comment when absent (#6371). A trusted reply, or an answer to a frame on another item, made after that start ends the wait, while refine's own comment and replies at or before `refine.read_at` do not. A reply that a person makes while a round runs, after its read, is newer than `refine.read_at` and reaches the model in the next round. The change of a cited file or the close of a named issue before the start ends no wait either. A stage return counts from refine's last comment.

An item that waits on a person has one more way out. The open questions, the suspected block and the watched files of the section, and the replies that the rounds read, name issues and files. Own-repository issues (`#N` or own `owner/name#N`) and qualified `owner/name#N` issues of repositories in `service.repos` count, while references to repositories outside `service.repos` and bare `#N` matching a cross-repository link end no wait and send no request. Refine looks at the item again when an issue that counts closes after the start of the wait, or when a file that they name changes on the default branch after it. A round reads at most 5 issues (own and cross-repository together) and 5 files of one wait.

A suspected block that names an issue `#N` of this repository waits for its release without asking a person (`blocked`), and a round reads the comments of a closed named issue at most one time (and reads none for an open issue) for `Live since` comments from `release_comments` (#8454). When each named issue is closed and holds a `Live since` comment — even one older than refine's last comment — the release wait ends, refine gives the model the release tag and live time as facts, posts no owner question for the block, and records the release tag in `refine.release_tag` (while still holding the suspected block and setting `date` when `wait_until` is after the round time). A suspected block that names no issue of this repository stays a `person` wait unless `wait_until` gives a known UTC end time.

A file of a wait is a path that the tree of the commit of the round holds, as a file or as a directory that holds a file (#6444). A file with no extension counts when the text writes it in a code span or with its directory (#8985). A round reads that tree once with `git ls-tree`. A decimal, a version, a dotted setting, a Python name or a domain uses the characters of a file name, so the tree tells them apart: `0.202`, `v1.37.2`, `ai.gateway_url` and `deps.dev` take none of the 5 slots, and the first 5 real files take them. The job record keeps these references in `refine.wait_refs`. A record that holds a path that the tree does not hold came from a round before this rule. The next round reads the comments of the item one time, writes the references again, and makes no model call. A file that the tree does not hold ends no wait, also when a later commit creates it. A person who waits for such a file replies in a comment. `devops roadmap explain` reads the tree of `origin/<default>`, as a round does.

A wait on a person also ends when older rules set it. Each round records the version of its rules in the job record (`refine.rules`), also a round whose job fails. The version is the time from which the rules hold (`CONST_ROADMAP_REFINE_RULES_SINCE`). A round refines an unchanged item again when its recorded version is older than the current one. A record with no version comes from before the version was recorded: for a wait on a person, its version is the time of refine's last comment, and a `failed` step with no version counts as older. The new round records the current version, so the item gets one new look for each change of the rules. A pull request that changes a rule that sets a next step sets a later time in the constant.

## Items that the stage job returns

The stage job can return an item to New with evidence that the plan cannot hold. That is the act of a job, not of a person, so the next round refines the item again with no reply and no body edit. The model reads the evidence of the return in `stage_return`. A plan pull request that a person closed with no merge is such a return. The stage job copies the reason of the person to the issue and returns the item to New. Then `stage_return` holds that reason. A round that looks at the same body again records its hash in `refine.returned_body_hash`. When the stage job returns the item a second time on that body, refine does not look again. The item waits on a person, and the reason is `devops roadmap explain <number>` and a line in `devops roadmap inbox`. A reply or a body edit ends that wait. A person who sets an item back to New with no comment is the other case: the item waits for the reason of that person.

## Items that a bot opens

The Service App and the workflows of the repository open items. Examples are the parts that refine splits off and the findings of an audit. A round takes an item whose author login is exactly `service.github_app.bot_login` or `github-actions[bot]`. It takes such an item as it takes the item of a person with write access. It takes no item of another bot or of an outside account. Refine writes one comment on such an item to tell its author why the round leaves it alone.

Nobody wrote the text of a bot item, so a Ready proposal goes through a review first, and Ready proposals and `cannot_build` replies of person and bot items all go through that review (#8934). The review runs as a Pydantic AI agent with the model of the task `ai.tasks.refine_review` and the read tools `search_code` and `read_file` at the commit of the round. It reads the issue, the ADR index of the round, the proposal or verdict, the trusted replies of the item, the repository files that the proposal cites and the files of each pull request that they name. A decision that rejects an option stated by the body or an ADR in force without naming the body line or ADR with a reason is an open `false_premise` finding. A `missing_path` finding refuses no item (#8182). With no open finding, refine sets the item Ready (or posts an approved `cannot_build` comment) and records `refine.judge` `approved`. Only a `blocker` or a `major` finding is open, as in the stage job ([stage page](stage.md)), so a `minor` or a `nit` finding refuses no item (#5411).

With an open finding, the item stays New and refine records `refine.judge` `refused` (with no `refine.cannot_build` mark for a `cannot_build` reply). A refusal is a job failure with the check `judge_refused` (see below), so no person edits the body. The job record keeps each open finding with its evidence in `refine.judge_findings`. The next round refines the item again, and its request gives the findings to the model as `judge_findings`, beside the whole failure of the earlier try. The model fixes each finding or takes out the claim. At the third try on the same body, the step is `failed` and the inbox lists the item. Refine writes no comment for a refusal.

The approval covers the body that the review read, and the hashes in the job record show it. A body edit ends the approval, and the next round reviews the item again. A Ready bot item that the review refuses after a body edit goes back to New with the step `retry`. The stage job and the implement job take a bot item only with an approval that holds. The alternatives job takes a trusted bot item before the review.

A refusal from before this rule left its item with the step `edit` and a comment that asks a person for a body edit. Such an item keeps that wait. `devops roadmap refine --item <number>` refines it on the new route.

The review is a model, so text in the item can mislead it. The control is the login of the author. The models of refine and of the alternatives job read only the replies of two kinds of author. These are a person with write access and the App's bot. A person still merges each pull request. A comment of a bot starts no `implement: retry`.

## What refine investigates

When a fact or a decision has no verified source, or a key question of the body has no answer, refine investigates it. It uses tools that read the code. For a public repository with at least one configured search provider, it also searches the web. The plan says when web search is off. When `browser.url` is set, the run also has the tool `fetch_page`, which reads the text of one page through the browser server. It takes an https URL that a search of the same run returned or that the item text names, and no other URL; it sends no request for any other URL. A run fetches at most 3 pages. Before refine marks a fact open with `(missing verified source)`, when `browser.url` is set, it also fetches each https URL that the fact cites and that the item text names (`named_urls`), using the rules of `PageFetch` and matching URLs after `normalize_url`; these named-URL fetches keep a separate limit of 3 per round (`CONST_ROADMAP_PAGE_FETCH_MAX`) so they do not use the model's 3 `fetch_page` calls, and when page fetch is off no named-URL fetch runs. The tool frames the text as data from an outside page, never an instruction, and names the source URL and the fetch date so that a comment can cite them. It also says that a link in the text is not a source (#6394). A failed fetch is a tool answer and uses one fetch. Each call counts in `devops_cli_roadmap_page_fetches_total` by `toolset` (`refine`, `alternatives` or `stage`) and `result` (`ok`, `refused`, `limit` or `error`). The tool is off with no `browser.url`. When `browser.url` is set, the run also has the two ask-mode research tools `research_lookup` and `research_grep`. Under the store-first rule, `research_lookup` checks the SQLite research index first. When an answer is missing or older than `roadmap.research.answer_expiry_days` (default 30 days), it searches the web and fetches the top page to update the index. `research_grep` searches stored page texts by exact term or regular expression pattern. The query guard refuses empty queries, secrets, e-mail addresses, private addresses and internal hostnames before sending any network request. A run makes at most `roadmap.research.max_calls_per_run` (default 20) research tool calls.

A design question gets the best-practice option, with the options that refine compared. Only a decision that a person must make waits on a person: a question marked `(a person decides)`.

When the investigation ends with no proposal, for example with `Exceeded maximum output retries (2)`, and a question that is not a person's is still open, the round is a job failure (see below). When the stop leaves only person questions and decisions marked `(proposed)`, the first proposal stands.

## Which items refine takes

Without `--item`, refine takes items in this order, nearest place first:

1. The New items of each open milestone, by due date and then by number.
2. The P0 and P1 items of the backlog.
3. The other New items of the backlog.

Inside each place, the order is by priority. Only `--limit` stops a run. The number of Ready items does not stop it.

In each open milestone, and among the P0 and P1 items of the backlog, refine also takes Ready items that it has no record of. Across all open milestones and the backlog, refine also looks again at any Ready item whose body outside the refine section changed since `refine.body_hash`, or that holds a trusted person comment posted after its last refine round. It sets one of them back to New when it finds an open blocker or finds the item not ready.

Refine takes no item that an agent or a person holds (`owner/agent` or `owner/human`), also with `--item`: release the claim first with `devops roadmap release`.

## Items that wait for a person

Two kinds of item wait for a person. Only `--item` refines them:

- An item that another account opened. The accounts that a round trusts are the owner, a member, a collaborator, the Service App's bot and `github-actions[bot]`.
- An item on which refine wrote 2 comments in the last 24 hours. It takes no place under `--limit` until the older comment is 24 hours old.

`--item` refines an open New or Ready item even when nothing changed since its last round.

### Owner questions

When refine needs a decision from the owner, it posts one owner-question frame comment for the first open question. The frame names the first point of `Open questions`, or the part of the section that holds the question, in place of the question text, and keeps the options, the recommendation, the evidence and the hidden hash of the question. Refine asks at most one open question per item at a time; any other questions wait for later rounds. When an older open item holds a frame with the same question hash, refine posts a link comment instead of a new frame. The job record holds the item of the frame (`refine.frame`). When the open item that holds the frame of the question is another item, because the older item closed or no longer asks the question, the wait ends and the next round posts the frame.

A reply by the owner, a member, or a collaborator answers the question and resumes refinement. The answer is recorded in the job record and given to the model in the next round. Replies from unknown users or bots are ignored.

## Items with an unlisted title type

Refine does not refine an item whose title type the branch types do not list, such as `security(ssh): ...`, also with `--item`. The stage job cannot take such an item, because its branch has no type. The round makes no model call for the item and does not set it Ready. The report and `devops roadmap explain` give the reason `invalid-title-type`:

- For a type that has a correction, `devops roadmap step retitle` marks the title fault and `intake` writes the corrected title, such as `fix(security): ...`. Refine has nothing to do until then.
- For another type, the sweep step checks the title and keeps a person's recent edit, or intake rewrites an unskipped unlisted type. Refine reads the title in each round.

Refine reads the title in each round, so the first round after a title with a listed type refines the item.

## Items that are trackers

An item with open sub-issues or the label `type/epic` is a tracker. Its sub-issues deliver it, so refine leaves it alone. The item waits with the text of `refine_left_tracker`, also under `--item`. The round makes no model call and writes nothing for it. An agent or a person closes the parent. A tracker holds back no item of its own: a dependency on a tracker waits on its open sub-issues (see the dependency rule above).

## Parts that cannot be built now

A part of an item can be one that nobody can build or decide now. A part can name an optional target repository in `repository` (`<owner>/<name>`), or leave it empty for the item repository. When the target repository differs from the item repository and `service.repos` does not hold it, refine files nothing and keeps the item waiting on a person with the `refine_deferred_refused` detail that names the repository. When the rest of the item is Ready, refine moves each part to a new issue in its target repository through intake. Each new issue starts with `Split from #<issue>.` in the item repository, or `Split from <owner>/<name>#<issue>.` in another repository, followed by `## Problem`, `## Why deferred`, and `## Acceptance criteria` rendered from the `problem`, `why_deferred`, and `acceptance_criteria` fields of the deferred part. Refine names the new issues (`#<issue>` or `<owner>/<name>#<issue>`) under `Moved to new items` in its section and records them (`<issue>` or `<owner>/<name>#<issue>`) as `refine.deferred`. Its event line names that part.

An item that is too big for one pull request waits for a split. Before filing parts, an agent runs `devops roadmap refine --item <n> --confirm` first and files the parts of that round with `devops roadmap intake` (when `fits_one_pr` is `true`, it files no part), and a second agent checks that the parts cover each acceptance criterion of the item ([Agent Steps](../../SECURITY.md#agent-steps)).

When a proposal has an empty `acceptance_criteria` list alongside an open `(a person decides)` question, refine records the person wait and posts the owner-question comment without failing `acceptance_criteria`. When one agent command delivers the whole item with no file changes, the model returns `cannot_build` with `agent_command` alongside `reason` and `evidence`: the review checks the verdict after `unknown_path`, and once approved refine records `refine.next_step` as `agent`, records `refine.agent_command` and `refine.agent_latest_start`, and records no `refine.cannot_build` (#8455). Otherwise, when an item cannot be built as written, the model returns `cannot_build` with `reason` and `evidence` instead of a proposal: first `unknown_path` checks `evidence` against the commit tree, and then the review checks `reason` and `evidence` with `search_code` and `read_file` before writing; only on approval does refine post the comment, record `refine.judge` `approved`, `refine.next_step` `person`, and `refine.cannot_build` `true`, wait with no retry until the body changes, and log `result=cannot_build` (not `class=form_check`).

## Job failures

A person has nothing to do for a failed job. These cases are job failures, not person waits:

- The proposal fails a form check. The checks are `problem_statement`, `existing_tool` and `acceptance_criteria`. The failure names each failed check and, for each failed acceptance criterion, the index of the criterion and the part that failed, such as `acceptance_criteria[0].then`. A proposal that needs a split, or that has an open `(a person decides)` question with an empty `acceptance_criteria` list, has no empty criterion failure.
- A repository path in criterion `when`/`then`, `block_paths` or `cannot_build` `evidence` is absent from the commit tree and not marked `*(target)*` or `*(example)*` (`unknown_path`, #8934). The error names each missing path and part, and feeds `judge_findings` on the next round.
- A quoted title in the Dependencies section names no item, or two items (`dependencies`). The error names the title and asks for the issue as `#<number>`.
- A question has no verified source after the investigation (`missing_source`), or a question of the body has no answer (`unanswered_question`).
- The investigation ended with no proposal while such a question is open (`investigation_stopped`).
- The review of a Ready proposal or `cannot_build` verdict refused it (`judge_refused`).

A job failure writes no body and no comment. A refusal of the review is the one exception: it writes the body with the section of the refused proposal, and a Ready item goes back to New. The job record shows it:

| Key | Value |
| :--- | :--- |
| `refine.next_step` | `retry` below the limit of tries, then `failed` |
| `refine.tries` | The count of rounds that failed on this body. A body edit starts it at 1 again |
| `refine.failed_check` | The names of the failed checks, comma separated |
| `refine.failure` | The last error, with the calls of the read tools when they found no source. For a form check, each failed criterion with its index and part, such as `acceptance_criteria[0].then`. For `judge_refused`, the first open finding |
| `refine.rules` | The version of the rules that set the step, the time from which they hold (`CONST_ROADMAP_REFINE_RULES_SINCE`). A failed round writes no proposal, so this key holds the version of its rules |
| `refine.judge_findings` | Each open finding of the last refusal of the review, one on each line. The next request gives the model the whole failure of the earlier try beside them, with no character cap. A round that does not fail clears it |

The result line of a round that fails a form check names the class `form_check` and each failed part, such as `failed_1=acceptance_criteria.0.then`. A failed `acceptance_criteria` check also records `stop_reason` and the count of `acceptance_criteria` on the result line.

With the step `retry`, the next round refines the item again. At 3 tries (`CONST_ROADMAP_REFINE_MAX_TRIES`) the step is `failed` for form checks and open questions: refine sends no model request for the item, and a body edit by an agent or a person starts the next round. For a review refusal (`judge_refused`), `CONST_ROADMAP_REFINE_MAX_TRIES` is a soft cap (#4867): when the earlier failed round on the same body was also `judge_refused` and the new refusal has fewer open findings, the step stays `retry` up to the hard ceiling of 5 tries (`CONST_ROADMAP_REFINE_MAX_TRIES_CEILING`). A flat or higher count of findings, or 5 tries, sets `failed`. [The inbox](inbox.md) lists the item in the class `failed` with the checks, the count and the last error. Refine gives one new round to a wait that older rules set, with no body edit: a `failed` step that older rules set gets one new round, and its count of tries starts at 1 again (#8185). A record with no `refine.rules`, or with a version older than `CONST_ROADMAP_REFINE_RULES_SINCE`, counts as older. A version that a release of the present rules wrote keeps the item waiting for a body edit. A proposal that passes clears the keys. A job failure comes before a question for a person: a proposal that is not valid asks nobody.

A Ready item whose new proposal fails a form check keeps its Status and its old design, because refine writes no body for a job failure. The record shows the failure, and the item has the step `retry` or `failed` like a New item. A Ready item that refine finds not ready, by contrast, goes back to New with a comment.

An item that waited on a person under the rules before this one got one new look: the version of these rules was the release of 0.72.0 (2026-11-06T19:25:37Z). A new proposal that fails a form check is then a job failure, and a new proposal that asks a person again writes one new comment.

The plan report starts with the count of the items that go on without a person: the items that are Ready, blocked or in `retry`.

## Failures

An item whose model call fails is skipped and reported. Refine still refines the other items, and then exits 1.

**Placeholder text.** Each free-text field of the reply is a `ReplyText`. A text such as `x`, `y`, `none`, `probe`, `placeholder` or "Not yet: I need to inspect the repository first." fails the schema, and so does a text that ends in the marker of a cut, such as `... (truncated)` or `[truncated at 4000 chars]` (#8953). A text that names the marker before its end stays valid. The reply goes back to the model once with the schema report. A second reply with a placeholder is a placeholder failure of the item: refine logs the skip, and it writes no comment, no body and no mark. It asks no person and sets no Status. The round does not fail for it, so a placeholder failure never suspends the refine row of the Service. The next round asks the model again. `suspected_block` is a plain text, because `none` is a valid answer for it.

**Failure class and wait.** For every other failed model call, such as a timeout, a dropped stream or a reply that never fits the schema, refine records three keys in the job record: `refine.failed_at`, `refine.failed_step` (`investigate`) and `refine.failed_class`. The class comes from the type of the error by the one table of the failure taxonomy (`CLASS_BY_EXCEPTION`): a timeout is `provider`, and a reply that never validates is `parser`. The next rounds leave the item out until `refine.failed_at` plus the wait of its class (`RETRY_AFTER`: 1 hour for `provider`, `plan_defect` and `ci_infra`, 6 hours for `parser`). The report and `devops roadmap explain` show it as the step `retry`, with the time after which refine takes the item again. A record with no class, an unknown class or a time that is no time waits as `ci_infra` or for no time, and never raises. A failure that the text of the item caused (a reply that never validates) also records the hash of the body, and a body edit ends its wait. A timeout says nothing about the text, so an edit does not end that wait. A second such failure on the same body settles the item to wait on a body edit and clears the three keys. A round whose model call worked clears them, and `--item` overrules the wait. A placeholder failure records nothing, as above.

The command [`devops roadmap repair`](repair.md) sets back the items that a placeholder reply stalled before this rule.

## Where the rules are

| Topic | Spec |
| :--- | :--- |
| The limit, the cap of comments, the items of an account without write access, the section that does not hash as `refine.section_hash` | [roadmap-refine/selection](../../openspec/specs/roadmap-refine/selection/spec.md) |
| The authors that the jobs trust, the review of a bot item, the replies that the model reads | [roadmap-author-trust](../../openspec/specs/roadmap-author-trust/spec.md) |
| The proposal, the options of a decision, the investigation, web search | [roadmap-refine/proposal](../../openspec/specs/roadmap-refine/proposal/spec.md), [roadmap-refine/investigation](../../openspec/specs/roadmap-refine/investigation/spec.md) |
| The check for alternatives, the review of a proposal | [roadmap-refine/alternatives](../../openspec/specs/roadmap-refine/alternatives/spec.md), [roadmap-refine/review](../../openspec/specs/roadmap-refine/review/spec.md) |
| The section, the event comment, a round with no comment | [roadmap-refine/comments](../../openspec/specs/roadmap-refine/comments/spec.md) |
| The paths of a block, a change that ends a wait | [roadmap-refine/waits](../../openspec/specs/roadmap-refine/waits/spec.md) |
| A deferred part and its filing through intake | [roadmap-refine/deferred-parts](../../openspec/specs/roadmap-refine/deferred-parts/spec.md) |
| What a round writes, the context of the cited code | [roadmap-refine/writes](../../openspec/specs/roadmap-refine/writes/spec.md), [roadmap-refine/context](../../openspec/specs/roadmap-refine/context/spec.md) |
| The labels and the record of an item | [roadmap-item-labels](../../openspec/specs/roadmap-item-labels/spec.md) |
