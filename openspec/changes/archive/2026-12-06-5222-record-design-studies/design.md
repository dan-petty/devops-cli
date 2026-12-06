# Design

## Decisions

- Keep one copy of the hidden HTML comment block extractor in `src/devops_cli/roadmap/signal_link.py` by changing `_block_spans(body: str)` to return (1-based start line, text) pairs for CommonMark `html_block` spans. Both `parse_signal_links` and `parse_study_links` reuse that extractor so fenced code blocks are ignored identically and exact line numbers are reported on errors.
- Define a closed `StudyLine` model (`v`, `date`, `topic`, `decision`) with `StudyLineError(SignallinkError)` rejecting unknown fields, missing fields, booleans/wrong types, non-`YYYY-MM-DD` / invalid calendar dates, or empty strings, naming the 1-based line number in every error.
- Add `study_lines(snapshot: ListingSnapshot) -> dict[int, tuple[StudyLine, ...]]` in `src/devops_cli/roadmap/project_review/readers.py` reading only non-PR `IssueRecord` entries already stored in `snapshot.issues` without touching any GitHub client.
- Document `devops-study` in the Project Review Rules section of `docs/SELF_IMPROVEMENT.md` and in `devops-roadmap/SKILL.md` across all three synchronized skill roots (`.agents/skills`, `.claude/skills`, `.kilocode/skills`).

## Rejected alternatives

- Separate module (`roadmap/study_link.py`): rejected because it duplicates CommonMark HTML-block parsing.
- Storing study links in `.data/` or `docs/`: rejected because `.data/` is gitignored and `docs/` requires per-file review and drifts.
