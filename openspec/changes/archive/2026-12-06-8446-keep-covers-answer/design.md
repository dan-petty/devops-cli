# Design: #8446

## Overview

Each alternatives comment already records the state before that check via `MESSAGES.roadmap.alternatives_comment_before_tool` inside `alternatives_comment_changed` (`Before this check: <verdict>, tool <url>`). By finding the newest alternatives comment whose prior tool does not match `check.tool` (or names no tool), `covers_question` keeps every non-job, non-bot, non-`actor` reply after that cutoff and discards older replies once a transition involves another tool.

## Trade-offs

- **Choice**: Parse the before-tool URL from each alternatives comment and compare against `check.tool`. Uses existing comment data and requires no new job-record state.
- **Alternative**: Key answers on `refine.alternatives_asked`. Rejected because non-`covers` refine rounds clear that key.
- **Alternative**: Keep replies with no tool check. Rejected because a new tool requires a new decision.
