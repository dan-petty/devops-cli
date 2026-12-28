# roadmap-alternatives/comment Specification

## Purpose
The comment and the block that an alternatives check writes: their form, their markers, their window, and how a later check keeps them.

## Requirements

### Requirement: A check writes a comment, a block and a record
With `--confirm`, a check SHALL replace the block `devops-roadmap-alternatives:start` to `:end` in the body (or add it at the end), write `reply.tool_name` in the `Tool:` line when set, and record `checked_at`, `body_hash`, `verdict`, `tool`, and `tool_name` under `alternatives`. The block SHALL hold the check result, and the comment (when posted) the result-change event. The check SHALL NOT change labels or close the issue.

#### Scenario: A marker with no partner
- **WHEN** the body holds the start marker of the block as an HTML block on a line of its own with no end marker, or the end marker as an HTML block with no start marker before it
- **THEN** the item is skipped with a named reason, no comment and no block is written for it, and the person's text is not changed

#### Scenario: Refine ignores the job's writes
- **WHEN** the job has written its block and its comment on an item that refine left waiting on a person
- **THEN** refine hashes the body without the block, takes the comment as no reply, and the item still waits and no model call is made

#### Scenario: A covering tool
- **WHEN** a run with `--confirm` checks an item and the reply names a maintained covering tool whose facts were read
- **THEN** the issue has one comment with the marker, its body has one block with the verdict, the tool, the reason, the covers and the lacks, its job record has the four keys, its labels are unchanged and it is open

### Requirement: A check posts its comment only for a first or changed result
A check SHALL post one comment with the marker `devops roadmap alternatives` when the job record holds no `alternatives.verdict`, or when its verdict or its tool differs from `alternatives.verdict` or `alternatives.tool`. A check with the same result, and a check of a skip class, which has no evidence, SHALL post no comment. Every check SHALL write the block and the record, so `alternatives.checked_at` moves.

#### Scenario: A first check
- **WHEN** a check ends for an item whose job record holds no `alternatives.verdict`
- **THEN** the check posts its comment

#### Scenario: A recheck with the same result
- **WHEN** a recheck ends with the verdict and the tool that the job record holds
- **THEN** the check posts no second comment, the block shows the new date, `alternatives.checked_at` holds the new time, and the next selection does not take the item before the recheck days pass

#### Scenario: A recheck with a new verdict or a new tool
- **WHEN** a recheck ends with a verdict that differs from the record, or with a tool that differs from the record, or with a tool where the record holds none
- **THEN** the check posts one comment and records the new verdict, the new tool and the new date

#### Scenario: A skip class with a new result
- **WHEN** an item whose record holds the verdict `none` is now titled `docs(roadmap): a page`, and a check runs
- **THEN** the block holds `not-applicable`, the record holds `not-applicable`, and the check posts no comment

### Requirement: The comment lists the searches and the tools considered
The comment SHALL be the event of a change of the result. After the marker, one line SHALL say that the result in the block of the body changed, name the result before the check (its verdict and its tool, or no check), and say that refine decides what the new result means for the item. One `<details>` block whose summary is `Searches (<count>)` SHALL then hold every tool whose facts the run read, each answered search with its number of results, and the sources. No query SHALL be outside it.

#### Scenario: Two searches with results
- **WHEN** a run makes two searches and the fake search returns two results each
- **THEN** the folded block `Searches (2)` lists each query with `results: 2`, and no query is outside the block

#### Scenario: Two tools read
- **WHEN** the run reads the facts of two repositories and names one as the tool
- **THEN** the folded block lists both under `Tools considered:`, each with its license and last activity

#### Scenario: Ten searches
- **WHEN** a run makes ten searches and names a covering tool with three covers and three lacks
- **THEN** the comment outside the folded block holds only the marker and the line of the change, and the block `Searches (10)` lists the ten queries

#### Scenario: The result before the check
- **WHEN** a check with the verdict `partly` follows a check whose record holds `covers` with a tool, a check whose record holds `none` with no tool, or no check
- **THEN** the line of the change names `` `covers`, tool <url> ``, `` `none`, no tool `` or `no check`

### Requirement: A check never changes an earlier comment
A check SHALL add a new comment and SHALL NOT change the comment of an earlier check.

#### Scenario: A later check
- **WHEN** a second check of the same item writes its comment
- **THEN** the item has two comments and the first is unchanged

### Requirement: The model's text makes no live link or marker
The text of the model in the comment and the block SHALL make no image, no HTML tag, no mention, no link to a URL that no tool returned, and no comment marker.

#### Scenario: A reply with a mention and a forged marker
- **WHEN** the reply lists `@someone` and `<!-- devops roadmap alternatives -->` in what the tool covers, and the end marker of the block in what it lacks
- **THEN** the block holds the mention in a code span and no marker of its own except its two, the body holds no comment marker, and the comment holds one marker

#### Scenario: A second run within the recheck window
- **WHEN** a run with `--confirm` repeats within `roadmap.alternatives.recheck_days` on an item whose body did not change
- **THEN** the run makes no model call and writes nothing

#### Scenario: A person replies
- **WHEN** a person comments after the job's comment and a later check runs
- **THEN** the request to the model holds that comment in `replies`

### Requirement: A check writes its block and its marks with one request
With `--confirm`, a check SHALL write the new body with the job's block, and the marks of the job record, with one `PATCH` of the issue, and its comment, when it posts one, as a separate request after it. A stop of the Service after the write SHALL leave the block and `alternatives.checked_at` together. The dry-run plan SHALL list no separate write of the body, and SHALL list the comment with its condition.

#### Scenario: A stop after the write of a check
- **WHEN** a check writes the block and the Service stops right after the write
- **THEN** the body holds the block, the job record holds `alternatives.checked_at`, and the next selection does not take the item

#### Scenario: The requests of one check
- **WHEN** `--confirm` writes one check with a first result or a changed result
- **THEN** the run makes one write of the issue and one comment, and no label changes

#### Scenario: The requests of a recheck with the same result
- **WHEN** `--confirm` writes a recheck with the verdict and the tool of the record
- **THEN** the run makes one write of the issue and no comment, and no label changes

#### Scenario: The dry-run plan of a check
- **WHEN** `devops roadmap alternatives --dry-run --item 7` plans the writes
- **THEN** the plan lists one read of issue 7, one `PATCH` for the body with the marks, and the comment with the condition that the item is no skip class and that the check is a first one or that its verdict or its tool differs from the record

### Requirement: The comment shows every source
The folded block of the comment SHALL show every source of the reply, and SHALL leave none out.

#### Scenario: More than five sources
- **WHEN** the reply cites eight sources that the tools returned
- **THEN** the folded block shows all eight, no source is outside the block, and the comment has no line that counts sources left out

### Requirement: A job comment is not a reply

The request SHALL leave out every trusted comment that holds a marker of
`CONST_ROADMAP_JOB_COMMENT_MARKERS`, after the selection of the comments that follow the job's last
comment and before the cap of `CONST_ROADMAP_REFINE_MAX_REPLIES`. A comment of a person SHALL stay.

#### Scenario: An intake reason comment

- **WHEN** an item holds an intake reason comment and one person reply, and the job left no comment
- **THEN** the `replies` of the request hold only the person reply

#### Scenario: A refine comment after a check

- **WHEN** a check runs again after a refine comment
- **THEN** the `replies` of the request do not hold the refine comment

#### Scenario: A person reply after a check

- **WHEN** a person replies after the last alternatives comment
- **THEN** the `replies` of the request hold the person reply

### Requirement: The block holds the result of the check
The block SHALL hold the current result of the check: the date, the verdict, the skip class, the basis of a verdict of the job, the tool line, the model's reason, and what the tool covers and lacks. The prompt SHALL ask for a brief reply. The job SHALL refuse a reply with no reason, SHALL refuse no reply for its length and SHALL cut no text of it. No line of the comment of a check SHALL be a line of its block.

#### Scenario: A block
- **WHEN** a check ends with a covering tool
- **THEN** the block names the verdict, the tool, its URL, its license, its last push and its maintained state on one line, the reason, and the lists of covers and lacks

#### Scenario: A reply with no reason
- **WHEN** the model replies with no reason
- **THEN** the reply fails the schema of the output and the model is asked again

#### Scenario: A reply longer than the prompt asks
- **WHEN** the model replies with a reason of six sentences and five long items in `lacks`
- **THEN** the model gets no request to write the reply again, and the block holds the whole reason and each item

#### Scenario: The block and the comment of one check
- **WHEN** one check with the verdict `covers`, `partly`, `rejected`, `in-use` or `none` builds its block and its comment
- **THEN** no line of the comment other than the marker is a line of the block

### Requirement: A marker bounds a block only as an HTML block
A check SHALL treat a marker as a block boundary only where CommonMark parses it as an HTML block of its own. A marker on the last line of a comment or a declaration SHALL be a boundary too. So SHALL a marker line in an HTML block that only a blank line ends, if it starts the job blocks at the end. Each other marker that a person writes SHALL stay their text. The check SHALL add its block at the end of a body with no such pair. A boundary marker with no partner SHALL stop the write.

#### Scenario: The body quotes both markers
- **WHEN** a body quotes the alternatives start marker and the alternatives end marker in code spans, with the word to between them
- **AND** the body holds no alternatives block
- **THEN** the check writes its block at the end of the body
- **AND** the quoted sentence still reads the start marker, to, and the end marker in code spans

#### Scenario: The check replaces a real block
- **WHEN** the body holds an alternatives block whose start marker and end marker are each an HTML block on a line of its own
- **THEN** the check replaces that block and keeps every character outside it unchanged

#### Scenario: A person opens a comment above the block
- **WHEN** the body holds an alternatives block, and a person opens an HTML comment above it and does not close it
- **AND** the check runs three times on the item
- **THEN** the start marker ends the comment and bounds the block
- **AND** the first write replaces the block in place
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person opens a declaration above the block
- **WHEN** the body holds an alternatives block, and a person writes `<!DOCTYPE html` above it with no `>`
- **THEN** the start marker ends the declaration and bounds the block

#### Scenario: A person removes the blank line above the block
- **WHEN** the body holds an alternatives block, and a person puts a `<details>` part or `<div>x</div>` directly above it
- **AND** the check runs three times on the item
- **THEN** the first write adds a blank line after the text of the person and replaces the block in place
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person writes a lone start marker in a div block
- **WHEN** a body holds no alternatives block, and a person writes the start marker of the check in a `<div>` block
- **THEN** the check writes its block at the end of the body and keeps each line of the `<div>` block

### Requirement: A check keeps its block readable after an open block
The check SHALL close a code fence or an HTML block that its own text leaves open, before its end marker. When the body ends in an open code fence or HTML block where the check adds its block, the check SHALL close that block on a line of its own before the start marker. The check SHALL record as `alternatives.body_hash` the hash of the body that it writes, so the next run finds one block and reads the item as unchanged.

#### Scenario: The text of a person leaves a code fence open
- **WHEN** the body of a person ends in a code fence that it does not close, and the check runs three times on the item
- **THEN** the first write adds the close of the fence on a line of its own before the block
- **AND** the text of the person stays at the start of the body
- **AND** after each run the body holds one block that a read finds, and only the first run checks the item

#### Scenario: The text of a person leaves a pre block open
- **WHEN** the body of a person ends in a `<pre>` HTML block that it does not close, and the check runs three times on the item
- **THEN** the first write adds `</pre>` on a line of its own before the block, and after each run the body holds one block and only the first run checks the item

#### Scenario: The reason of the model opens a code fence
- **WHEN** the reason in the reply of the model opens a code fence and does not close it, and the check runs three times on the item
- **THEN** after each run the body holds one block that a read finds, and only the first run checks the item

### Requirement: A check replaces its block in a block that a person leaves open
A fenced code block or an HTML block that no close ends runs to the end of the body. The check SHALL read the job blocks at the end of such a block as its end. The check SHALL close the open block on a line of its own before the first of these blocks. The check SHALL replace its block in place. A refine section that the open block holds SHALL stay a section that a read finds. Each other job block marker in the open block SHALL stay the text of the person.

#### Scenario: A person opens a code fence above the block
- **WHEN** the body holds an alternatives block, and a person opens a code fence above it and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write adds the close of the fence on a line of its own before the start marker
- **AND** the first write replaces the block in place
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person opens a pre block above the block
- **WHEN** the body holds an alternatives block, and a person opens a `<pre>` block above it and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write adds `</pre>` on a line of its own before the start marker, and after each run the body holds one block

#### Scenario: A refine section comes first in the open block
- **WHEN** a person opens a code fence above a refine section that an alternatives block follows, and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write adds the close of the fence before the refine start marker, and the refine section stays before the block
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person quotes a block of the check in an open fence above the block
- **WHEN** a person quotes a block of the check in a code fence above the block of the check
- **AND** the person writes more text in the fence and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write closes the fence before the block of the check and replaces that block in place
- **AND** the quote keeps each of its lines, and only the first run checks the item

#### Scenario: A person quotes one marker in an open fence
- **WHEN** a person quotes the start marker of the check in a code fence that they do not close
- **AND** the body holds no block of the check
- **AND** the check runs three times on the item
- **THEN** the first write closes the fence at the end of the body and adds the block after it
- **AND** the quote keeps each of its lines, and only the first run checks the item

### Requirement: A check that writes no link keeps the links of an earlier check
The check SHALL write the links of the reference step only in mode `on`, and only when the step ran to its end or found a link. A step that failed or passed its bound, and a step in mode `plan` or `off`, SHALL leave the links of the block and `alternatives.refs` as they are.

#### Scenario: A failed step in mode on
- **WHEN** the setting is `on`, the record of an item holds one permalink, and the code search of the recheck fails
- **THEN** the block and `alternatives.refs` hold that permalink after the write, and the counter gets no new point with the result `linked`

#### Scenario: A recheck in mode plan
- **WHEN** the record of an item holds a permalink and a documentation link, and the setting changes to `plan` or `off`
- **THEN** the block and `alternatives.refs` are the same after the recheck

### Requirement: A check writes its block into the body that the issue holds
A check SHALL read the body directly before its write. When the text that the check read is the same, it SHALL put its block in the present body. So a refine section that came during the check stays. A round and the `publish` phase of a pod SHALL do the same.

#### Scenario: Refine writes its section while the model works
- **WHEN** refine writes its wait section after the check read the item and before the check writes
- **THEN** the body holds the section and the block, and the record holds the verdict

### Requirement: A check whose item changed writes no result
A check whose text changed since the read SHALL write no block, no verdict and no comment. The same SHALL hold for a check whose write the store refuses before its `PATCH`. The check SHALL log one WARNING line that names the item, and no result line. It SHALL record no failed check, so the item stays due with no delay. An edit that the `PATCH` replaced is no such case: the check SHALL raise `RoadmapEditLostError`.

#### Scenario: Refine writes its section after the body check
- **WHEN** refine writes its wait section after the check compared the body and before the check writes
- **THEN** the body keeps the section, and the item gets no block, no verdict and no comment
- **AND** the record holds the check-in `changed`, and the next round takes the item

#### Scenario: A person edits the text during the check
- **WHEN** a person edits the body outside the job blocks while the model works
- **THEN** the check writes nothing, and the next round checks the new text

#### Scenario: A person edits the text in the moment of the write
- **WHEN** a person edits the body between the `GET` and the `PATCH` of the write of a check
- **THEN** the check ends with `RoadmapEditLostError`, and no line says that the job skipped the item
