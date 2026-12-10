# Design

## Decisions

- The answer is lines and not pages, as `search_code` answers: the model needs the place of a match, and the URL of each line stays available to a later `fetch_page`.
- The helpers move to `agent_run.py`, where `ok_answer`, `empty_answer` and `cut_answer` already live. This avoids an import cycle and a second copy.
- The page limit applies after the line filter, so a pattern that matches few pages is not starved by newer pages that have no matching line.
- The index and the tool share one line rule (`line_matches`): the term ignores case, as SQLite `LIKE` does, and the term and the pattern match on the same line. A page that the index returns always has a matching line.
- A URL is never cut, because a later `fetch_page` needs it whole.

## Rejected alternatives

- Cut the joined page text with a character cap only: the first match could sit past the cap, and the model would read the start of a page and not the match.
- Import `refine_investigation.py` from `ask_tools.py` inside the function: it hides the cycle and keeps the helpers in the wrong module.
