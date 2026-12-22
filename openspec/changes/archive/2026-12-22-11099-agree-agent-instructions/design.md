# Design

## Decisions
- Each instruction takes the form of the document that owns its topic. The owner documents do not change.
- Rule 9 says "docs", because Vale checks only Markdown files. The owner approved the smaller scope on 2026-12-22.

## Rejected alternatives
- Remove rule 9: rejected, because `CONTRIBUTING.md` and `openspec/specs/docs-ste-style/spec.md` name "AGENTS.md rule 9".
- Use the full sentence of the template in line 3 ("link to this file"): rejected, because `AGENTS.md` held 4,483 of its 4,500 characters (`CONST_AGENTS_MD_MAX_CHARS`). The short form gives 4,495 characters.
