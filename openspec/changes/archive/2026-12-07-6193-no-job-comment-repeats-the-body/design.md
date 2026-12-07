# Design

## Decisions

### The check lives in the store fake

Each job that writes a comment through the store goes through `InMemoryRoadmapStore.job_comment`, so one check there covers every such job test. A content line is judged against the body of the target issue at the time of the post, so an old comment and a person comment are not in play.

### HTML tags and markers are not content

A job closes a fold with `</details>` and opens a block with a marker, and a person may write the same tags. A line that starts with `<`, `#` or a fence, a blank line and a table rule are structure, not a repeat.

### Fix the jobs at the source

The alternatives comment is built from the check, so it leaves out the reference sections, and the folded list of sources leaves out the links that the block lists. The text is built so, and no text is cut after it is built.

### The incident comment is an EVENT with one fact

The shared writer hashes the `facts` of an EVENT and posts it once for each open issue. The repeat comment holds the class key only, so its hash is stable across runs.

## Rejected alternatives

- A body read in `write_job_comment` before each post. Rejected: one GitHub read for each comment, and a refusal in product code.
- An incident STATE comment that each run edits with the last active time. Rejected: one GitHub write every 11 minutes while an alarm stays active.
- Keep the links in the comment and drop them from the block. Rejected: the block is the current result of the check.
