# Proposal: research_grep returns capped match lines

## Why
Issue #9211. `research_grep` joined the whole text of each stored page that matched, with no cap. In the 7 days to 2026-12-09 the p99 of the answer was about 629,000 characters in refine and about 287,000 in alternatives, and the highest p99 of all other tools was about 8,550. About 10 answers carried about 2.2 million characters, and each later request of the run sent that text again. `devops_cli_roadmap_tool_cuts_total` never counted a cut, because the tool called no cut helper. The index had no expiry filter and no limit, kept one row for each question and URL, and a bad pattern raised out of the tool.

## What Changes
- `ResearchAsk.grep` returns the matching lines as `url:line:content`, each cut to `SEARCH_LINE_CHARS` (200) around the match (a long URL stays whole and keeps 20 characters of content), and cuts the answer with `cut_with_cap` and `cut_answer`, so the cut is counted.
- `cut_with_cap`, `CUT_NOTICE`, `CAP_LINES`, `CAP_CHARS` and `SEARCH_LINE_CHARS` move from `refine_investigation.py` to `agent_run.py`, next to `cut_answer`. `ask_tools.py` cannot import `refine_investigation.py`, because that module imports `ask_tools.py`. `refine_investigation.py` imports the names from `agent_run.py` and keeps its exports.
- `ResearchIndex.grep` skips an expired row, returns a page once (the newest row), and stops at `GREP_PAGE_LIMIT` (5) pages. A page counts when one line holds the term and matches the pattern, so a match across two lines is no match, as in `grep`.
- A call with no term and no pattern, and a pattern that is no regular expression, give an error answer. The error for no input does not use a research call.
- The two documents of the tool name the new answer. The tool docstring tells the model that it needs a term or a pattern.

## Capabilities
- Modified: `roadmap-ask-tools`.

## Impact
An answer of `research_grep` stays near 8,000 characters. A run no longer sends hundreds of thousands of characters with each later request, and the answer can no longer pass the context window of the model. After the release, `histogram_quantile(0.99, sum by (row) (increase(devops_cli_roadmap_tool_answer_chars{tool="research_grep"}[7d])))` shows a p99 near 8,000, and `devops_cli_roadmap_tool_cuts_total{tool="research_grep"}` counts cuts.

## Feasibility
- `ask_tools.py` (before the change) joined `f"URL: {m.source_url}\n{m.text}"` for each match and called no cut helper. `ResearchIndex.grep` had no `LIMIT`, no `expiry` filter and no guard for `re.compile`.
- `grep` of `src` shows that `cut_with_cap` is used by `search_code`, the name list tool and the numbered read of `refine_investigation.py` only, so the move changes no caller.

## Existing Tool Considered
The project helpers `cut_with_cap` and `cut_answer` already give the 8,000-character cap and the cut metric to the other tools. A SQLite `WHERE expiry > ?` filter covers the expiry. Python `re` stays the matcher. No outside tool is needed.
