# Design

## Decisions

- The guard reads each string of the whole `MESSAGES` catalog and not only `MESSAGES.roadmap`: the scan finds nothing else on main, so a wider guard costs nothing and catches the same fault in another group.
- The guard reads code spans only, as the docs check does. A command with no code span is prose and stays unread.
- The comment marker keeps its value because it is data that older comments hold (`CONST_ROADMAP_RETITLE_COMMENT_MARKER`). Its comment says so.

## Rejected alternatives

- Name no command in the three messages: the Service runs the step, but a person who sets a title still needs the name of the job that acts on it, and `devops roadmap step retitle` exists.
- Rename the comment marker: older comments hold `<!-- devops roadmap retitle -->`, so the code would stop finding them.
