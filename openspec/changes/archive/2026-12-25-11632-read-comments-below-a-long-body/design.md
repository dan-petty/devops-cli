# Design: #11632

## Decisions
1. **One parameter, `start_line`.** One number reaches each part of an issue and of a pull request, and each piece of a comment that is longer than one answer. `read_file` of the same agent has a parameter with this name and meaning.
2. **The notice gives whole calls.** The agent copies `read_issue(number=1, start_line=353)`. It names `repo` only when the item is in another repository than the task item.
3. **The masker reads the whole text for each page.** So no cut can hide a secret from the masker. The masker can make one line of many, such as a key block, so the start of a part comes from the masked lines of the parts before it.
4. **A line longer than one answer counts as more lines.** GitHub stores a paragraph as one line, and a body or a comment can hold 65536 characters. Without this rule, the text after the limit of one such line stays out of reach.
5. **The data note is on each page and counts in the limit.** A limit that leaves no room for text after the note counts as the smallest one that does, because `roadmap.task.read_max_chars` accepts each number from 1.

## Rejected alternatives
- **The comments before the body.** Many comments then hide the body, and the text after the limit stays out of reach. #4780 has 58739 characters, so no order fits in 8000.
- **A parameter that names the part (`part="comments"`).** A comment longer than one answer needs a second parameter for its place. #11599 has 7 comments on 2 pages.
- **A character offset.** An offset can start in a word, and `read_file` counts lines.
- **A store of the text for the next page.** The session holds the ETag answers of GitHub (`src/devops_cli/github/session_transport.py`), so a second store saves only a place in the request budget.
- **A higher limit.** The issue excludes it: the body of #4780 alone has 42353 characters.
