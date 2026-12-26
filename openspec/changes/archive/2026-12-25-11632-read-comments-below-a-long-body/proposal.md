# Proposal: #11632

## Why
The task agent cannot read the comments of an issue that has a long body (#11632). `read_issue` puts the title, the state, the labels, the body and then the comments in one text, and `cut_with_cap` cuts the end of that text at `roadmap.task.read_max_chars` and at 240 lines. No argument of the tool gives the rest, and the notice `(more lines are left out)` does not say that comments exist. A long body of a pull request hides its changed files, its checks and its comments in the same way.

## What Changes
- `read_issue` and `read_pull_request` of `src/devops_cli/roadmap/task_github.py` get the parameter `start_line`, the first line of the text to read.
- A cut answer ends with exact calls: one for the next lines, and one for each part that it did not reach. The heading of a part holds its count, such as `Comments (2)`.
- The masker reads the whole text before the cut, as before. A line longer than one answer counts as more lines, so no text is out of reach.

The change fits one pull request.

## Capabilities
- `roadmap-task`: the requirement "The task agent reads GitHub items" states how the agent reads the rest of a cut answer.

## Impact
- An issue or a pull request that fits in one answer gives the same answer as before. The limits, the trust rule, the refusal of other repositories and `search_issues` do not change.
- Each page reads the item from GitHub again. The session sends conditional requests (`src/devops_cli/github/session_transport.py`), and each one takes a place in the request budget of the Service.

## Feasibility
With the limit of 8000 characters, a stub issue with a trusted body of 20000 characters and two trusted comments gives an answer with no comment and no count. After the change, the tools read these items of this repository on 2026-12-25:

| Item | Call for the comments in the first answer | Answers for the whole text |
| --- | --- | --- |
| #4780 | `Comments (11): call read_issue(number=4780, start_line=353).` | 8 |
| #11599 | `Comments (7): call read_issue(number=11599, start_line=126).` | 3 |
| #11402 | `Comments (7): call read_issue(number=11402, start_line=159).` | 4 |

10 issues of the numbers 11600 to 11639 and 20 pull requests of the numbers 11605 to 11631 fit in one answer. Each one gave the same text and metadata before and after the change.

## Existing Tool Considered
#6189 corrected the same defect for the stage planner with a `start_line` parameter and a notice that gives the next call. That code left the tree with the tool that used it. This change uses the same form, and it keeps `cut_with_cap` and `cut_answer` of `agent_run.py`. No open tool pages the text of a GitHub item for a model. The cost is about 40 lines of code.
