# roadmap-refine/waits Specification

## Purpose
How a refined item waits: the paths and the blockers that cause a block, the end of a wait, and the reads of the comments of a waiting item.

## Requirements

### Requirement: Refine records the paths that cause a block
When refine leaves an item New with a dependency or suspected block, it SHALL record `refine.block_paths` from valid `block_paths` in the commit tree: unique, without line numbers, up to five, and none outside the repository. If any entry is a missing repo path, refine SHALL fail `unknown_path` instead. It SHALL record no path with no block or dependency.

#### Scenario: A proposal cites paths that the checkout holds and paths that it does not hold
- **WHEN** one proposal has a suspected block and `block_paths` `src/sample.py:1`, `../CONTEXT.md`, `/etc/hosts`, `src/sample.py` and `CONTEXT.md` (with `src/sample.py` and `CONTEXT.md` tracked), and another proposal cites `src/missing.py`
- **THEN** the first records `refine.block_paths` `src/sample.py,CONTEXT.md`, and the second fails form check `unknown_path` with no `refine.block_paths`

#### Scenario: A proposal with no block
- **WHEN** the proposal of a New item gives `block_paths` `src/sample.py` and has no suspected block and no dependency
- **THEN** the job record holds no `refine.block_paths`

### Requirement: A change to the code that a block cites ends the wait
Without `--item`, `devops roadmap refine` SHALL look at an unchanged waiting item again when a commit on the default branch changed one of its recorded `refine.block_paths` at or after `refine.read_at` (or refine's last comment when absent). Otherwise the item SHALL keep waiting with no model call.

#### Scenario: The cited path changes after refine's last comment
- **WHEN** an item waits on an open blocker, or on a suspected block, with `refine.block_paths` `src/sample.py`, and a commit on the default branch changes `src/sample.py` five minutes after refine's last comment on the item
- **THEN** the next round refines the item again, with one model call, and the item is not waiting

#### Scenario: The cited path does not change after refine's last comment
- **WHEN** an item waits on an open blocker with `refine.block_paths` `src/sample.py`, the newest commit that changed `src/sample.py` is one day before refine's last comment, and a later commit changes only `CONTEXT.md`
- **THEN** the next round leaves the item waiting on its blocker and makes no model call

#### Scenario: The dry-run plan of a round
- **WHEN** `devops roadmap refine --dry-run` plans a round without `--item`, and when it plans a round with `--item 7`
- **THEN** the round's plan lists one read of the newest commit that changed each cited path of a waiting item, under the condition that no reply follows the start of the wait, and the plan with `--item` lists no such read

#### Scenario: A cited path that changed before a round with no comment
- **WHEN** a commit changes the cited path of a waiting item, the look that it starts finds the same wait and posts no comment, and two more rounds run
- **THEN** the change gave one model call, and the item holds one refine comment

### Requirement: A second stage return on the same body waits on a person
A round that refines an unchanged item after a stage return SHALL record its body hash in `refine.returned_body_hash`. Any other round SHALL clear the key. An item whose `refine.returned_body_hash` equals its `refine.body_hash` and that the stage job returned again SHALL wait on a person, with the reason that the job returned it twice on the same body, and with no model call. A reply or a body edit SHALL end that wait.

#### Scenario: The second return
- **WHEN** refine set an item Ready, the stage job returned it, refine looked again and set it Ready, and the stage job returned it again
- **THEN** the item waits on a person with the reason "The stage job returned the item to New twice on the same body. A reply or a body edit makes refine look at it again." and the round makes no model call

#### Scenario: A body edit between two returns
- **WHEN** a person edits the body of an item after its first return
- **THEN** the next round refines the item and clears `refine.returned_body_hash`

### Requirement: A wait on a person ends when a cause that its text names ends
Without `--item`, `devops roadmap refine` SHALL re-evaluate a person-waiting item when an own issue, a `service.repos` qualified `owner/name#<n>` issue (recorded in `refine.wait_refs`), or a tracked file ends after wait start. `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` SHALL count own and cross-repo issues together. Prior closes, non-`service.repos` refs (with zero store reads), cross-repo link bare numbers, and the item itself SHALL end no wait.

#### Scenario: A named issue closes after the comment
- **WHEN** an item waits on a person, an open question of its refine section asks about #12, and #12 closes after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: A named issue of another service repository closes after the wait start
- **WHEN** an item waits on a person, its wait text names `<owner>/<other>#12` with `<owner>/<other>` in `service.repos`, and that issue closes after `refine.read_at`
- **THEN** a refine round without `--item` records `<owner>/<other>#12` in `refine.wait_refs` and refines the item again after the close

#### Scenario: A repository outside service.repos ends no wait
- **WHEN** an item's wait text names `<owner>/<outside>#12` with `<owner>/<outside>` absent from `service.repos`
- **THEN** the round drops the reference, sends zero requests to `<owner>/<outside>`, and keeps the wait

#### Scenario: Combined issue limit across repositories
- **WHEN** a wait text names 6 total issues across own `#<n>` and `service.repos` `owner/name#<n>` references
- **THEN** `refine.wait_refs` keeps only the first 5 issues together

#### Scenario: A named issue closed before the comment
- **WHEN** an open question of the refine section names #12 and #12 closed before refine's last comment
- **THEN** the item keeps waiting and the round makes no model call

#### Scenario: A named file changes with no recorded block path
- **WHEN** an item waits on a person with no `refine.block_paths`, an open question of its refine section names `src/sample.py`, and a commit on the default branch changes that file after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: A reply names the issue
- **WHEN** the refine section names no issue, a reply that the round read names #12, and #12 closes after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: Pull request of another project
- **WHEN** a wait text contains `an ansible-lint release with the fix of PR #5240` and `https://github.com/ansible/ansible-lint/pull/5240`
- **THEN** the wait-reference reader omits `#5240`

#### Scenario: Qualified reference of another or the own repository
- **WHEN** a wait text for `dan-petty/homelab` contains `blocked by ansible/ansible-lint#5240`, `needs owner/other#9` (with `owner/other` in `service.repos`), or `needs dan-petty/homelab#61`
- **THEN** the wait-reference reader drops `ansible/ansible-lint#5240` and retains `owner/other#9` and `#61`

### Requirement: An open dependency outside a cycle blocks the item
`devops roadmap refine` SHALL give an item the next step `blocked` when its validated proposal has no open question, fits one pull request and names a dependency that gives an open blocker (the rule of `roadmap-dependency-cycle`), and no dependency leads back to the item. It SHALL record the open blockers and SHALL NOT set the Status to Ready. A Ready item SHALL go back to New. A closed dependency and the parent tracker SHALL NOT hold the item back.

#### Scenario: A complete proposal with one open dependency
- **WHEN** a New item has a complete proposal with one open dependency (no open question, no split, no suspected block)
- **THEN** the next step is `blocked` with that issue, the refine record holds its number, and the item stays New

#### Scenario: A Ready item with an open dependency
- **WHEN** the proposal of a Ready item meets the same conditions, and a person runs refine for the item with `--item`
- **THEN** the item goes back to New, with the next step `blocked` and its number in the refine record

#### Scenario: A closed dependency
- **WHEN** a New item has a complete proposal with one closed dependency (no open question, no split, no suspected block)
- **THEN** the next step is `ready`, the refine record holds no blocker, and the item is Ready

#### Scenario: The parent tracker as the one dependency
- **WHEN** a New item has a complete proposal whose one dependency is the open parent tracker of the item
- **THEN** the next step is `ready`, the refine record holds no blocker, and the item is Ready

#### Scenario: Another tracker as the one dependency
- **WHEN** a New item has a complete proposal whose one dependency is another open tracker with the open sub-issues B and C
- **THEN** the next step is `blocked` with `#B` and `#C`, and the refine record holds `B,C`

### Requirement: The last blocker to close ends the block
A blocked item SHALL wait while the issues that its record names give an open blocker (the rule of `roadmap-dependency-cycle`), with no model call. The round after the last blocker closes, or after the last recorded issue stops being a blocker, SHALL refine the item again. A recorded issue that is now the parent tracker of the item SHALL end the wait, and a recorded issue that is now another tracker SHALL give the wait its open sub-issues. `devops roadmap explain` SHALL give the same wait.

#### Scenario: The last blocker closes
- **WHEN** an item waits on two open dependencies, one of them closes, and then the other closes
- **THEN** the round after the first close leaves the item waiting on the second, with no model call. The round after the second close refines the item with one model call and sets it Ready

#### Scenario: The recorded blocker is now the parent tracker
- **WHEN** a round recorded the item as blocked on an open issue, and that issue is now the parent tracker of the item
- **THEN** `refine_left_out` gives no wait, and the next round refines the item and sets it Ready

#### Scenario: The recorded blocker is now another tracker
- **WHEN** a round recorded the item as blocked on an open issue, and that issue is now a tracker with the open sub-issues B and C
- **THEN** the next round leaves the item waiting on `#B` and `#C` with no model call, and `refine_left_out` names `#B, #C`

### Requirement: A read of the comments of a waiting item is recorded
When a round reads the comments of an item that waits and finds no reply, `--confirm` SHALL record `refine.comments_seen` (the count of the listing), `refine.commented_at` (the time of refine's last comment) and `refine.wait_refs` (the issues, then the paths that the tree of the commit of the round holds, that the wait text names). A round that finds the same values in the record SHALL write nothing for the item.

#### Scenario: A wait on a person that names an issue and a path
- **WHEN** an item waits on a person, an open question of its refine section names issue 3 and the path `src/sample.py`, and a round runs with `--confirm`
- **THEN** the job record holds `refine.comments_seen` `1`, `refine.commented_at` with the time of refine's comment, and `refine.wait_refs` `#3,src/sample.py`

### Requirement: An unchanged waiting item costs no comment read
Without `--item`, a round SHALL read no comment of an item that waits on a blocker or on a person, whose body is unchanged, whose count of comments is the recorded `refine.comments_seen`, and whose recorded `refine.wait_refs` holds no path that the tree of the commit of the round lacks. The item SHALL keep waiting on its next step, and the round SHALL make no model call for it.

#### Scenario: A second round after the record
- **WHEN** an item waits on an open blocker, and a round has recorded the read of its comments
- **THEN** the next round lists the item as waiting on its blocker, reads no comment of the item and makes no model call

### Requirement: The exits of a wait need no comment read
A round SHALL end the wait of an item whose count of comments equals `refine.comments_seen`, with no read of its comments, when blockers close or a recorded `refine.block_paths` or `refine.wait_refs` entry changes at or after `refine.read_at` (or `refine.commented_at` when absent). `updated_at` SHALL NOT count.

#### Scenario: A blocker closes
- **WHEN** a recorded wait holds a blocker, and a person closes the blocker
- **THEN** the next round refines the item, and the `updated_at` of the item is the one it had before

#### Scenario: A cited path changes
- **WHEN** a recorded wait cites `src/sample.py`, and a commit changes that path five minutes after `refine.commented_at`
- **THEN** the next round refines the item, and the `updated_at` of the item is the one it had before

### Requirement: A new comment ends the saving
A round SHALL read the comments of an item that waits when its count of comments differs from `refine.comments_seen`. A trusted reply made after the start of the wait (`refine.read_at`, else refine's last comment) SHALL end the wait. A comment that is no reply SHALL cost one read, and the round SHALL record the new count.

#### Scenario: A reply
- **WHEN** a person replies to the comment of an item that waits on a person with a recorded wait
- **THEN** the next round reads the comments of the item and refines it

#### Scenario: A comment of another job
- **WHEN** the alternatives job comments on an item with a recorded wait
- **THEN** the next round reads the comments of the item once and keeps it waiting, and the round after it reads none

### Requirement: The dry run lists the record of a waiting item
The dry-run plan of a round without `--item` SHALL list the read of the issue and the write of its job record under the condition that the round read the comments of the waiting item and its job record does not hold what they gave. The plan with `--item` SHALL list none.

#### Scenario: The plan of a round
- **WHEN** `devops roadmap refine --dry-run` plans a round without `--item`, and a round with `--item 7`
- **THEN** only the first plan lists the record of the waiting item

### Requirement: Refine reads a dependency that the body names by its title
Refine SHALL add to the dependencies of a proposal each issue that the Dependencies section of the body names by a quoted Conventional Commit title: the one open Item of a trusted account with that exact title, else the one closed one (`roadmap-author-trust`). A list item that names `#N` SHALL name its issue by the number. A title that names no such Item or two of them SHALL fail the round with the job check `dependencies`, and the error SHALL ask for `#<number>`.

#### Scenario: An open issue named by its title
- **WHEN** the Dependencies section names the quoted title of an open issue and the proposal names no dependency
- **THEN** the item has the next step `blocked` with that issue, and the refine section lists the issue under Dependencies

#### Scenario: A closed issue named by its title
- **WHEN** the Dependencies section names the quoted title of a closed issue
- **THEN** the item reaches Ready, and the refine section lists the issue under Dependencies

#### Scenario: A title that names no single issue
- **WHEN** the Dependencies section names a quoted title that no issue has, that two open issues have, or that only an issue of an outside account has
- **THEN** the item has the next step `retry`, `refine.failed_check` is `dependencies`, `refine.failure` names the title and asks for `#<number>`, and refine wrote no comment

#### Scenario: Quoted text that is no title, and an item with a number
- **WHEN** the Dependencies section holds a quoted tool name, and a list item that names `#N` and a title that no issue has
- **THEN** the round has no job failure

### Requirement: A person wait that older rules set gets one new look
A round that writes a proposal SHALL record `CONST_ROADMAP_REFINE_RULES_SINCE` as `refine.rules`. A round SHALL refine an unchanged item that waits on a person when its `refine.rules` is older than that constant, or, when the record holds none, when refine's last comment is older. A wait on a person that the current rules set SHALL stay. A wait that holds `refine.cannot_build=true` SHALL count as older when its record holds no version.

#### Scenario: A wait from before the rules
- **WHEN** an item waits on a person since a refine comment older than the rules, its record holds no version, and its body is unchanged
- **THEN** the next round refines it and records the current version, and a round after it that gets the same question again makes no model call

#### Scenario: A wait with the current version
- **WHEN** an item waits on a person, and its record holds the current version while refine's comment is older than the rules
- **THEN** the next round leaves it waiting on a person and makes no model call

#### Scenario: A cannot_build wait with no version and with an older version
- **WHEN** one item holds `refine.next_step=person`, `refine.cannot_build=true` and no `refine.rules`, a second item holds the same wait with a `refine.rules` older than the constant, a third item holds the same wait with the current version, and the body of each is unchanged
- **THEN** the round refines the first two items and records the current version in `refine.rules` of each, and it leaves the third item waiting

### Requirement: A dependency cycle gives a person step that names it
`devops roadmap refine` SHALL decide the cycle step from the open blockers of its new proposal against the round's graph, giving `person` when a dependency leads back, naming the cycle in the detail and under Suspected block, and recording no open blocker.

#### Scenario: Two items in a cycle
- **WHEN** a refine round reads a store where the record of A names B and the Dependencies section of B names A, and each proposal keeps its dependency
- **THEN** the step of A and of B is `person`, each detail names its cycle, no open issue is a blocker of either, and each refine section names the cycle under its Suspected block heading

#### Scenario: Reply removes the last edge
- **WHEN** a person reply removes the last edge of a cycle, no body names this edge, the model proposal names no dependency, and `uv run pytest tests/roadmap/refine/test_roadmap_refine_cycle.py -k reply_removes_edge` runs
- **THEN** the test asserts that the same round gives the item no `person` cycle step and sets its Status to Ready

### Requirement: A cycle keeps an item out of Ready and ends its wait
Refine SHALL NOT set the Status to Ready for an item in a cycle, and a Ready item in a cycle SHALL go back to New. A round SHALL end the recorded wait of an item whose record holds the step `blocked` when that item is in a cycle, and SHALL end a `person` wait whose recorded cycle no longer exists in the current bodies and records of the open items. `devops roadmap explain` SHALL give the answer that the round gives.

#### Scenario: The Status of an item in a cycle stays New
- **WHEN** a refine round finds item A in a cycle whose proposal passes every form check
- **THEN** the step of A is `person` and the Status of A stays New, so the stage job takes no Ready item that a cycle holds back

#### Scenario: The recorded wait of a blocked item in a cycle ends
- **WHEN** a refine round finds item A whose record holds the step `blocked` on the open item B, and the record of B or its Dependencies section names A
- **THEN** the round refines A and records the step `person` with the cycle

#### Scenario: Explain ends the wait that the round ends
- **WHEN** a person runs `devops roadmap explain` for item A whose record holds the step `blocked` on the open item B, and the record of B or its Dependencies section names A
- **THEN** the refine line of the output says that refine takes the item, and names no wait on the open issue

#### Scenario: Other body removes the edge
- **WHEN** a person removes the edge `#2 → #1` from the body of #2, the next round refines #1, and `uv run pytest tests/roadmap/refine/test_roadmap_refine_cycle.py -k stale_cycle_wait_ends` runs
- **THEN** the test asserts that the round clears the `person` wait of #1 and sets its Status to Ready

### Requirement: An issue reference under Dependencies names a blocker
Refine SHALL read each `#N` under the Dependencies heading of the body as a dependency of the proposal, also in a sentence of prose, unless the requirement "A link under Dependencies names no blocker" leaves it out. It SHALL keep this dependency when the proposal of the model leaves it out. Only an edit of the body or the close of the issue SHALL end this dependency.

#### Scenario: A blocker list item, a line of references and a Merge first line
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the list item `- #4989`, the paragraph `#5134, #5135` and the paragraph `Merge first: #5136`
- **THEN** `body_dependencies` returns `[4989, 5134, 5135, 5136]` in the order of the section

#### Scenario: A paragraph that opens with references and goes on in prose
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraph `#4884, #4889, #3917. The scheduled reindex waits for #4566.`
- **THEN** `body_dependencies` returns `[4884, 4889, 3917, 4566]`

#### Scenario: A Depends on line
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraph `Depends on #5356. The acceptance needs the running server.` and then the paragraph `It does not wait for #5343.`
- **THEN** `body_dependencies` returns `[5356]`

#### Scenario: A blocker in a sentence that opens with other words
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraphs `#5421 (merged first).` and `Open the pull request after the pull request of #5234 merges.`
- **THEN** `body_dependencies` returns `[5421, 5234]`

#### Scenario: The hold line of the freeze
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds as its first item `- #6521 (hold: incremental work on the stage, implement and fix-checks jobs waits for the re-architecture of #6519)`
- **THEN** `body_dependencies` returns `[6521]`

#### Scenario: A number that the proposal leaves out
- **WHEN** the Dependencies section of a person holds `Start this item after #N.`, `#N` is an open item, and the proposal names no dependency
- **THEN** the item has the next step `blocked` with `#N`, and the refine section lists `#N` under Dependencies

#### Scenario: A dependency that only an earlier round named
- **WHEN** the body has no Dependencies section of a person, the section of refine lists `#N`, and the new proposal names no dependency
- **THEN** the validated proposal holds no dependency

### Requirement: A link under Dependencies names no blocker
Refine SHALL read no dependency from a block that starts with `None` or `No`, from a `#N` after a link word of its sentence (`Part of`, `Child`, `Tracker`, `Related`, `Source` or an owner decision), from a sentence with a reverse phrase such as `needs this item`, `this item blocks` or `is the parent`, from a block whose issue merges in either order, or from a `#N` in parentheses with other words. A sentence ends at `.`, `;`, `!`, `?` or a line end.

#### Scenario: A source line after None
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds `None.` and then `Source: #4989` as a separate paragraph
- **THEN** `body_dependencies` returns an empty list

#### Scenario: A parent, a child, a related issue and a reverse link
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraphs `Part of #5014`, `Child 5 of #4893`, `Related: #4408`, `#4691 needs this item` and `This item blocks #5134 step 6`
- **THEN** `body_dependencies` returns an empty list

#### Scenario: A blocker and a reverse sentence in one paragraph
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraph `#4550 puts the dependencies of the catalog first. #4691 needs this item.`
- **THEN** `body_dependencies` returns `[4550]`

#### Scenario: A parent after a blocker, a parent tracker and a merge in either order
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraph `Merge first: #4835, child 8 of #4833.` and the list items `- #4517 is the parent tracker.` and `- #6347 (open): changes the verdict too. Rebase before the second of the two merges.`
- **THEN** `body_dependencies` returns `[4835]`

### Requirement: A non-blocker mention under Dependencies holds nothing back
The stage job and the implement job SHALL give no reason for an open issue that the body names only as a non-blocker mention under Dependencies. They SHALL name only an open issue that the section names as a blocker.

#### Scenario: An open related issue
- **WHEN** the Dependencies section of a Ready item holds `Related: #4408`, and issue `#4408` is open
- **THEN** the stage job and the implement job give no reason for the item, and neither reason names `#4408`

#### Scenario: An open issue on a Depends on line
- **WHEN** the Dependencies section of a Ready item holds `Depends on #4408`, and issue `#4408` is open
- **THEN** the stage job and the implement job give the reason that names `#4408`

#### Scenario: A held item
- **WHEN** the Dependencies section of an item holds the hold line `- #<hold> (hold: ... of #<tracker>)` and then `Related: #<related>`, and the three issues are open
- **THEN** `open_dependency` gives a reason that names `#<hold>` only

### Requirement: A wait records only the paths that the tree holds
A round SHALL record in `refine.wait_refs` only the paths that the tree of the commit it reads holds, as a file or as a directory that holds a tracked path.

#### Scenario: A decimal, a version, a dotted setting and a domain before two real files
- **WHEN** a wait text names `0.202`, `v1.37.2`, `ai.portkey_url` and `deps.dev` before two files that the tree holds, and `text_paths` reads the text with that tree
- **THEN** the round records the two files in `refine.wait_refs` and none of the four other values

### Requirement: The five-path cap counts only the paths that the tree holds
`text_paths` SHALL apply `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` after it drops the candidates that the tree does not hold, so the first five real paths take the slots.

#### Scenario: Six real files
- **WHEN** a wait text names six files that the tree holds, and `text_paths` reads it with that tree
- **THEN** the round records the first five files and drops the sixth

### Requirement: A path that a period or a comma follows is kept
The cited-path pattern SHALL accept a period or a comma after a path, so `text_paths` finds a file that ends a sentence.

#### Scenario: A sentence ends on a path
- **WHEN** a wait text names a file that the tree holds and a period or a comma follows the path, and `text_paths` reads it with that tree
- **THEN** the round records that file

### Requirement: A value that the tree does not hold costs no commits read
The wait check MUST read no commits for a candidate that the tree does not hold, because the round drops it before it writes `refine.wait_refs`.

#### Scenario: A decimal beside a real file
- **WHEN** a wait text names a decimal and a file that the tree holds, and `path_changed_at` reads each recorded path
- **THEN** the store reads the commits of the file and records no read of the decimal

### Requirement: A directory that the tree holds is a watched path
`text_paths` SHALL keep a directory of the tree as a watched path, because a commit changes the files under it.

#### Scenario: A directory that holds a file
- **WHEN** a wait text names a directory and the tree holds a file under that directory, and `text_paths` reads it with that tree
- **THEN** the round records the directory

### Requirement: The explain verdict reads the tree of the default branch
`devops roadmap explain` SHALL give `refine_left_out` the tracked paths of `origin/<default>`, which it fetched, so it gives the verdict that a round of the Service gives (#3483), whatever branch the clone holds.

#### Scenario: A person asks why an item waits
- **WHEN** a person runs `devops roadmap explain` on an item whose wait text names a real path and a decimal
- **THEN** the verdict reads the real path alone, through `refine_left_out`

#### Scenario: The clone holds another branch
- **WHEN** a wait names a file that `origin/main` holds and the `HEAD` of the clone does not, and a commit changed that file after the start of the wait
- **THEN** `devops roadmap explain` says that refine takes the item

### Requirement: Each path of a run of paths is kept
The cited-path pattern SHALL leave the separator after a path to the next path, so `text_paths` finds each path of a run of paths that one space each separates.

#### Scenario: Four paths in a row
- **WHEN** a wait text reads `Read a.py b.py c.py d.py` and `text_paths` reads it with no tree
- **THEN** `text_paths` gives `a.py`, `b.py`, `c.py` and `d.py`

### Requirement: A record that holds a path that the tree lacks is read again
A round SHALL read as not current a recorded `refine.wait_refs` that holds a path that the tree of its commit lacks. The round SHALL read the comments of the item once, record the references that the tree filter keeps, read no commits of a value that the tree lacks, and make no model call for an item that still waits.

#### Scenario: A record written before the tree filter
- **WHEN** an item waits on a person, its count of comments is the recorded `refine.comments_seen`, and its recorded `refine.wait_refs` is `0.202,src/sample.py`, which a round wrote before the tree filter
- **THEN** the next round records `refine.wait_refs` `src/sample.py`, reads no commits of `0.202` and makes no model call, and the round after it reads no comment of the item

### Requirement: A file that the tree of the round does not hold ends no wait
A round SHALL end no wait for a path of the wait text that the tree of its commit does not hold, so a file that a later commit creates, or that a commit deleted after the record, ends no wait. A person who expects such a file SHALL reply in a comment, which ends the wait.

#### Scenario: A named file that the tree does not hold
- **WHEN** an item waits on a person, an open question of its refine section names `src/sample.py`, the tree of the round does not hold that file, and a commit changes it after refine's last comment
- **THEN** the item keeps waiting and the round makes no model call

### Requirement: A job block marker ends the Dependencies section
Refine SHALL read the Dependencies section of the body up to the first line that ends it. The next heading of the same or a higher level ends the section. The start or the end marker of a job block (`devops-roadmap-refine` or `devops-roadmap-alternatives`) also ends it. A marker SHALL end the section where the rule of each job block reader reads it as a bound. A heading inside a job block SHALL start a section. A marker in a code span or inside a paragraph SHALL NOT end the section.

#### Scenario: An alternatives block after the Dependencies section
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds `None.`
- **AND** the next line, with no heading between, is the start marker of an alternatives block
- **AND** the Lacks list of that block holds `- Two-container template integration that #5506 adds`
- **THEN** `body_dependencies` returns an empty list

#### Scenario: The Dependencies part of the refine block
- **WHEN** `body_dependencies` reads a body with no Dependencies heading outside the refine block
- **AND** the `### Dependencies` part of the refine block holds `- #4989` and is the last part of the block
- **AND** an alternatives block whose Lacks list holds `- A tool that #5506 adds` follows the refine end marker
- **THEN** `body_dependencies` returns `[4989]`

#### Scenario: Person text after the refine end marker
- **WHEN** `body_dependencies` reads a body with no alternatives block
- **AND** the `### Dependencies` part of the refine block holds `- #4989` and is the last part of the block
- **AND** the paragraph `Depends on #8888.` follows the refine end marker
- **THEN** `body_dependencies` returns `[4989]`

#### Scenario: A Dependencies section after the end marker of an alternatives block
- **WHEN** `body_dependencies` reads a body that holds an alternatives block whose Lacks list holds `- A tool that #5506 adds`, and after its end marker the heading `## Dependencies` and the list item `- #4989`
- **THEN** `body_dependencies` returns `[4989]`

#### Scenario: A marker in a code span
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds a paragraph and then the list item `- #4989`
- **AND** the paragraph quotes the start marker of an alternatives block in a code span (`CONST_ROADMAP_ALTERNATIVES_START_MARKER`)
- **THEN** `body_dependencies` returns `[4989]`

#### Scenario: A comment that a person leaves open above an alternatives block
- **WHEN** `body_dependencies` reads a body with the heading `## Dependencies`, the list item `- #4989`, the line `<!-- note` with no close, and an alternatives block whose Lacks list holds `- A tool that #5506 adds`
- **THEN** `body_dependencies` returns `[4989]`

#### Scenario: A code fence that a person leaves open above the refine section
- **WHEN** `body_dependencies` reads a body that opens a code fence and does not close it
- **AND** after the fence the body holds the refine section, whose `### Dependencies` part holds `- #4989`
- **AND** an alternatives block whose Lacks list holds `- A tool that #5506 adds` follows the section
- **THEN** `body_dependencies` returns `[4989]`

### Requirement: A blocked wait that older rules set gets one new look
A round SHALL refine an unchanged item that waits on `NextStep.BLOCKED` when its `refine.rules` is older than `CONST_ROADMAP_REFINE_RULES_SINCE`, or, when the record holds no version, when refine's last comment is older. A blocked wait that the current rules set SHALL stay while a recorded blocker remains open.

#### Scenario: Record older than the current rules with an open recorded blocker
- **WHEN** an item holds `refine.next_step` `blocked` with an open recorded blocker and `refine.rules` (or, when absent, refine's last comment) older than `CONST_ROADMAP_REFINE_RULES_SINCE`
- **THEN** the next round refines the item once and records `CONST_ROADMAP_REFINE_RULES_SINCE` as `refine.rules`

#### Scenario: Record at the current rules with an open recorded blocker
- **WHEN** an item holds `refine.next_step` `blocked` with an open recorded blocker and `refine.rules` equal to `CONST_ROADMAP_REFINE_RULES_SINCE`
- **THEN** the round keeps the item waiting on `blocked` and makes no model call

#### Scenario: The body still names an open dependency under the current rule
- **WHEN** the new look runs for an item whose body still names an open issue in its Dependencies section under the current rule
- **THEN** the round keeps `refine.blocked_by` naming that open issue, updates `refine.rules` to `CONST_ROADMAP_REFINE_RULES_SINCE`, and the next round keeps it waiting

### Requirement: Refine guide names the cycle step
The refine guide SHALL name the dependency cycle step in its list of next steps and state that only an open dependency outside a cycle makes an item wait.

#### Scenario: Guide text check
- **WHEN** `git grep -n -i "cycle" -- docs/roadmap/refine.md` runs
- **THEN** the command prints the line of the cycle step in the list of next steps, and the line of the rule that only an open dependency outside a cycle makes an item wait

### Requirement: Live release comments resolve release waits without asking a person
Refine SHALL read `release_comments` comments at most once per closed issue named in a suspected block (never for open ones), hold unlive release waits in `NextStep.BLOCKED` without an owner question, clear live release waits with the release tag recorded in `refine.release_tag` and passed to the model, and keep `NextStep.PERSON` when the block names no issue that holds the item back.

#### Scenario: Named issue closed and live ends the wait and records the tag
- **WHEN** a refine round evaluates a suspected block naming own-repository issue `#N` that is closed with a `Live since` comment, or when `#N` receives a `Live since` comment after the item started waiting
- **THEN** refine reads closed named issues at most once per round (and zero times for open ones), passes the tag and live time to the model, posts no owner question, and records the release tag in `refine.release_tag`

#### Scenario: Open or unlive named issue waits without owner question
- **WHEN** a refine round evaluates a suspected block naming an open own-repository issue or a closed one without a `Live since` comment
- **THEN** refine posts no owner question, sets `NextStep.BLOCKED` with `refine.blocked_by` naming the issue, and keeps `NextStep.PERSON` when the block names no issue that holds the item back

### Requirement: Post-release live proofs use Pending an agent after the release
`refine` and `resolve_answer` SHALL share one helper to route post-release live proofs and live reads to `Pending an agent after the release` (naming command, earliest start, and retention-based latest start) while keeping `Pending a person after the merge` for owner-only merge steps. `CONST_ROADMAP_REFINE_RULES_SINCE` MUST match `docs/roadmap/refine.md`.

#### Scenario: Live proof criterion vs merge criterion
- **WHEN** `validate_proposal` receives a post-release live-proof question or a merge question
- **THEN** the live-proof question adds `Pending an agent after the release` without `a person MUST complete`, and the merge question adds `Pending a person after the merge`

### Requirement: An agent route records an ordered command list
A `cannot_build` reply that gives an ordered list of commands SHALL record the list in `refine.agent_command`, one command on each line in order, and SHALL record `refine.next_step=agent` without setting `refine.cannot_build`. The list SHALL hold at most `CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS` commands, and each command SHALL be one line of text.

#### Scenario: An agent route with two commands
- **WHEN** `plan_refine` receives a `cannot_build` reply whose `agent_command` list holds two commands
- **THEN** refine records `refine.next_step=agent`, `refine.agent_command` with the two commands in order, and no `refine.cannot_build`, and the comment of the round names both commands in order

#### Scenario: One-command agent item
- **WHEN** `plan_refine` receives a `cannot_build` reply with an `agent_command` list of one command
- **THEN** refine records `refine.next_step=agent`, `refine.agent_command`, and `refine.agent_latest_start` without `refine.cannot_build`

### Requirement: Refine cites and watches files with no extension
`devops roadmap refine` SHALL recognize repository paths with no extension in whole-string fields (`block_paths`, answer sources), in free text (`text_paths`, `cited_paths`) when enclosed in code spans or containing `/`, and SHALL accept only git `blob` objects when verifying answer sources or collecting cited files while retaining `#6444` tree filtering for waits.

#### Scenario: Files with no extension are watched, cited, and verified only as blobs
- **WHEN** free text cites `Dockerfile`, `Makefile`, or `.devcontainer/Dockerfile` in code spans, or a proposal cites `Dockerfile:2` or `Makefile` in `block_paths` or sources, while `src` is a directory
- **THEN** `text_paths`, `_block_paths`, `cited_paths`, `_collect_cited_files`, and `_is_valid_source` include valid files with no extension, ignore bare unquoted words, and reject `src` as a source or cited file

### Requirement: Owner-only steps keep a person step even when naming a command
`post_merge_step_kind` SHALL return `PostMergeStepKind.PERSON` when `owner_class_of` matches the question or answer, so refine adds `Pending a person after the merge` and no `Pending an agent after the release` for an owner-only step that names a `devops` command.

#### Scenario: Owner-only step naming a devops command
- **WHEN** refine evaluates a `person` key question whose step names an owner-only class (`releases`, `risk acceptance`, or `config edits` including `devops infra onboard ... --confirm`) and a `devops` command
- **THEN** `post_merge_step_kind` returns `PostMergeStepKind.PERSON` and refine adds `Pending a person after the merge` with no `Pending an agent after the release`.

### Requirement: Date-based waits end at wait_until without asking a person
When a proposal sets `wait_until` (`AwareDatetime`, refusing naive timestamps) after the round time with no open question, split, blocker, or cycle, refine SHALL record `NextStep.DATE` (`date`) and `refine.wait_until`, keep `suspected_block` while `wait_until` is future, post no owner question, end `_still_waiting` at `refine.wait_until` without reading comments, wake `due_jobs` at `refine.wait_until`, show the date in `explain`, and omit it from person waits in `inbox`.

#### Scenario: Proposal with future wait_until becomes a date wait
- **WHEN** `check_ready` and `next_step_of` evaluate a proposal with `suspected_block` and `wait_until` 1 day after the round time and no open question, blocker, split, or cycle
- **THEN** `check_ready` returns `False`, `next_step_of` returns `NextStep.DATE` with the end time, and `owner_question_of` returns `None`

#### Scenario: Date wait ends at deadline without reading comments or calling a model
- **WHEN** `_still_waiting` checks an item holding `refine.next_step` equal to `date` and `refine.wait_until`
- **THEN** `_still_waiting` keeps the wait 1 second before `refine.wait_until` and returns `None` at `refine.wait_until` without calling the comment reader or model client

#### Scenario: Naive wait_until rejected and explain/inbox/due_jobs reflect wait_until
- **WHEN** `RefinementProposal` validates a naive `wait_until` datetime, or `due_jobs`, `explain_item`, and `read_inbox` inspect an item in a `date` wait
- **THEN** `RefinementProposal` raises `ValidationError`, `due_jobs` excludes `Job.REFINE` 1 second before `refine.wait_until` and includes it at `refine.wait_until`, `explain` prints the end time, and `inbox` does not list the item as a person wait

### Requirement: A qualified reference under Dependencies names a blocker of another service repository
The reader of the Dependencies section SHALL return a qualified `owner/name#<n>` reference as a blocker of the item, in the form `owner/name#<n>` and in the order of the section, when `owner/name` is in `service.repos`. A bare `#<n>` SHALL stay the number of an issue of this repository. A reference to a repository outside `service.repos` SHALL name no blocker, and the round SHALL send no request for it.

#### Scenario: A reference to a service repository
- **WHEN** a unit test gives the Dependencies reader a section that holds `dan-petty/infra#7`, and `dan-petty/infra` is in `service.repos`
- **THEN** the result holds `dan-petty/infra#7` and no bare `7`

#### Scenario: A reference to a repository outside service.repos
- **WHEN** the section holds `acme/other#9`, `acme/other` is absent from `service.repos`, and the round runs against a fake store that counts its calls
- **THEN** the result holds no blocker, and the fake store records no call for `acme/other`

#### Scenario: A bare reference stays an issue of this repository
- **WHEN** the section holds `#12`
- **THEN** the result holds the number `12` and no qualified reference

### Requirement: Refine gives an item with an open cross-repository blocker the blocked step
`devops roadmap refine` SHALL give an item the next step `blocked` when the Dependencies section of its body names an open issue of a `service.repos` repository, and SHALL NOT give it `person` for that blocker. It SHALL record that blocker in `refine.blocked_by` as `owner/name#<n>`, and a blocker of this repository SHALL stay a bare number in the record.

#### Scenario: An open blocker of another service repository
- **WHEN** a unit test refines an item whose body names `dan-petty/infra#7` under Dependencies, `dan-petty/infra` is in `service.repos`, and a fake store shows that issue open
- **THEN** the next step is `blocked`, `refine.blocked_by` holds `dan-petty/infra#7`, and no step is `person`

#### Scenario: An own-repository blocker stays a number
- **WHEN** the Dependencies section names the open issue `#12` of this repository
- **THEN** `refine.blocked_by` holds `12`

### Requirement: A recorded cross-repository blocker ends the block when it closes
A round SHALL keep an item blocked while a recorded `owner/name#<n>` blocker of a `service.repos` repository is open, and SHALL refine the item again after that issue closes. The round SHALL read the state of that blocker from the store of its repository. A recorded reference to a repository outside `service.repos` SHALL hold the item back never and SHALL send no request.

#### Scenario: The recorded cross-repository blocker closes
- **WHEN** an item waits with `refine.blocked_by` holding `dan-petty/infra#7`, the fake store of `dan-petty/infra` shows that issue open, and then that issue closes
- **THEN** the round before the close leaves the item waiting with no model call, and the round after the close refines the item again

#### Scenario: A recorded repository outside service.repos
- **WHEN** `refine.blocked_by` holds `acme/other#9`, and `acme/other` is absent from `service.repos`
- **THEN** the round counts no blocker, keeps no wait on it, and sends no request to `acme/other`

### Requirement: A suspected block that names an open service-repository issue records a blocker
Refine SHALL read the issue references of a suspected block, and when one names an issue of another `service.repos` repository that is open, the round SHALL record it in `refine.blocked_by` as `owner/name#<n>` and set the next step `blocked` with no owner question. A closed issue, and a reference to a repository outside `service.repos`, SHALL name no blocker, and the round SHALL send no request for it.

#### Scenario: An open issue of a service repository in the suspected block
- **WHEN** a round evaluates a suspected block that names `dan-petty/homelab#306`, `dan-petty/homelab` is in `service.repos`, and a fake store shows that issue open
- **THEN** the next step is `blocked`, `refine.blocked_by` holds `dan-petty/homelab#306`, and the record holds no `owner_question.hash`

#### Scenario: A closed issue of a service repository
- **WHEN** the suspected block names `dan-petty/homelab#306` and the fake store of `dan-petty/homelab` shows that issue closed
- **THEN** the next step is `person`, and `refine.blocked_by` holds no reference

#### Scenario: A reference to a repository outside service.repos
- **WHEN** the suspected block names `acme/other#9`, `acme/other` is absent from `service.repos`, and the round runs against a fake store that counts its calls
- **THEN** the next step is `person`, and the fake store records no call for `acme/other`

### Requirement: A cited path does not end a cross-repository block wait
An item with the next step `blocked` that holds a blocker of another `service.repos` repository SHALL wait while that issue is open. A change of a path that the wait text of the item cites, which is not the block, SHALL NOT give the item a new look, and the round SHALL keep the wait with no model call. The close of that issue SHALL give the item a new look.

#### Scenario: A cited path of the wait text changes
- **WHEN** an item waits with `refine.blocked_by` holding `dan-petty/homelab#306` and `refine.wait_refs` holding `dan-petty/homelab#306,CONTEXT.md`, a commit after `refine.read_at` changes `CONTEXT.md`, and that issue is open
- **THEN** the round leaves the item in its wait with no model call and records no new comment

#### Scenario: The recorded blocker closes
- **WHEN** `dan-petty/homelab#306` closes while the item holds it in `refine.blocked_by`
- **THEN** the next round refines the item again

### Requirement: A trusted reply ends a cannot_build wait
A wait that holds `refine.next_step=person` and `refine.cannot_build=true` SHALL end when the owner, a member or a collaborator replies after the comment of the round that recorded the wait, or after `refine.read_at` when the record holds it. A reply of an unknown account or of a bot SHALL keep the wait, and the round SHALL record the count of comments that it read. The round SHALL read no comment of the item while the count of its comments is the count that the record holds.

#### Scenario: A reply by the owner after the cannot_build comment
- **WHEN** an item holds `refine.next_step=person` and `refine.cannot_build=true` with the present `refine.rules`, and the owner replies after the comment of the round that recorded the wait
- **THEN** the next round refines the item again and the round before it made no model call

#### Scenario: The round records the count and then reads no comment
- **WHEN** a round reads the comments of an item that holds a `cannot_build` wait of the present rules and finds no trusted reply, and the next round runs while the count of comments is the same
- **THEN** the first round records that count in `refine.comments_seen`, and the next round reads no comment of the item

#### Scenario: A reply by an unknown account or a bot
- **WHEN** an unknown account and a bot reply to an item that holds a `cannot_build` wait, and no trusted person replies
- **THEN** the round keeps the item waiting with the line that names the trusted reply and the body edit, and it makes no model call

### Requirement: The latest start uses the shortest retention window
The `agent` route MUST set `refine.agent_latest_start` to the date of `refine.read_at` plus the shortest retention window of the commands in its list, which `agent_retention_days` gives for each command.

#### Scenario: Two commands with different retention windows
- **WHEN** a `cannot_build` reply holds a command with the 30-day window and a command with the 7-day window
- **THEN** `refine.agent_latest_start` is the date 7 days after `refine.read_at`

### Requirement: A qualified reference names its issue by the number
A list item or a paragraph of a Dependencies section that names an issue as `owner/name#N` SHALL give no quoted title, as one that names `#N` does.

#### Scenario: A qualified reference with a title beside it
- **WHEN** the Dependencies section of a New item holds `- owner/name#7 "feat(infra): the node".`, `service.repos` holds `owner/name`, and no issue of this repository has the title
- **THEN** the round has no job failure `dependencies`, and the item waits for `owner/name#7` only

#### Scenario: An issue of this repository has the same title
- **WHEN** an open issue of this repository has the title of that list item
- **THEN** the item does not wait for the issue of this repository

### Requirement: A verdict does not end a date wait
`due_jobs` SHALL leave out `Job.REFINE` until `refine.wait_until` for an item in a `date` wait, with or without `alternatives.verdict` in its record. An edit of the item text outside the marker blocks SHALL end the wait.

#### Scenario: An item in a date wait has a verdict
- **WHEN** `due_jobs` reads a New item that holds `refine.next_step` equal to `date`, a future `refine.wait_until`, the hash of its present text in `refine.body_hash`, and `alternatives.verdict` equal to `none`
- **THEN** the result does not contain `Job.REFINE`, and it contains `Job.REFINE` at `refine.wait_until`
