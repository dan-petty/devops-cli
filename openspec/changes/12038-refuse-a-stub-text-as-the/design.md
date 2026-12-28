# Design

## Context

See `proposal.md` - Why. `is_placeholder` (`src/devops_cli/roadmap/pull_form.py:154-158`) answers whether a text of a model reply stands in for the real text. `ReplyText` (`src/devops_cli/roadmap/pull_form.py:161-174`) refuses a placeholder with the schema error type `placeholder_text`, and refine sends that error back to the model once (`src/devops_cli/roadmap/refine/refine.py:772-812`).

The rule of `is_placeholder` today has two parts: the whole text is one of the 29 entries of `_PLACEHOLDERS` (`src/devops_cli/roadmap/pull_form.py:97-130`) after the characters of `_PLACEHOLDER_EDGES` (`:131`) at its two ends are removed, or the text starts with `not yet:` (`:134`). A stub of one more word, such as `Placeholder reason.`, is neither (proposal - Feasibility).

The judge of refine is a review by a model (`src/devops_cli/roadmap/refine/refine_judge.py:1-22`), and it approved the stub of the issue (`refine.judge: approved`).

## Goals / Non-Goals

**Goals:**

- Refuse a text whose first word is a placeholder word, so that a stub of any words after that word fails the schema with the type `placeholder_text`.
- Keep every text that a person or a model writes as a real text, in particular a sentence that uses a placeholder word after its first word, and the 7 real texts of `tests/roadmap/test_roadmap_pull_form.py:122-135`.
- Keep the exact-match rule, the `not yet:` rule, `ends_cut`, and each signature of `roadmap/pull_form.py` unchanged.

**Non-Goals:**

- Check a placeholder in the judge of refine, or add a rule to its prompt.
- Change a text that holds a stub in its middle or at its end, such as `A real sentence and then placeholder`.
- Read a leading character that `_PLACEHOLDER_EDGES` does not hold, such as an em dash.

## Decisions

### D1: The first-word rule lives in `is_placeholder`

`is_placeholder` calls a new helper `_first_word`, which removes the leading characters of `_PLACEHOLDER_EDGES` from the text, takes the first token, removes the characters of `_PLACEHOLDER_EDGES` at its two ends, and casefolds it:

```python
def _first_word(text: str) -> str:
    """The first word of `text` after the leading whitespace and punctuation, without case."""
    kept = text.lstrip(_PLACEHOLDER_EDGES)
    word = kept.split(maxsplit=1)[0] if kept else ""
    return word.strip(_PLACEHOLDER_EDGES).casefold()


def is_placeholder(text: str) -> bool:
    """Whether `text` stands in for the real text, such as `x`, `placeholder`,
    "Not yet: I need to inspect the repository first." or "Placeholder reason." (#12038)."""
    kept = text.strip(_PLACEHOLDER_EDGES).casefold()
    return (
        kept in _PLACEHOLDERS
        or _first_word(text) in _PLACEHOLDER_LEAD_WORDS
        or text.strip().casefold().startswith(_PLACEHOLDER_LEAD)
    )
```

The plan-run probe of the algorithm printed `14 14` for the sizes of the two tables, then `True` for `Placeholder reason.`, `Placeholder evidence.`, `Placeholder with different words.`, `  - PLACEHOLDER value.` and `TODO: run the script`, and `False` for `The placeholder of the template stays in the body.`, `Draft the release notes`, `Ignore the pending items`, `The probe shows the path`, `None of the tests pass.`, `Test results show a pass.` and `x-ray the cache`.

The rule runs during schema validation, so it covers each field that uses `ReplyText` and the reply of `CannotBuild` with no change to those classes. A refused reply goes back to the model once and writes nothing on a second refusal, which is the route that a reply of `placeholder` takes today (`tests/roadmap/refine/test_roadmap_refine_placeholder.py`, `test_two_placeholder_replies_write_nothing_and_ask_no_person`).

### D2: The 29 entries of `_PLACEHOLDERS` are decided one by one

The plan-run probe of `_PLACEHOLDERS` gave the count `29` and the entries `bar, body, description, draft, fixme, foo, ignore, lorem ipsum, n/a, na, none, nothing, pending, placeholder, placeholder not final, probe, summary, tbd, temporary, test, text, title, todo, why, wip, x, xx, xxx, y`.

The first-word table `_PLACEHOLDER_LEAD_WORDS` holds the 14 words that no real sentence of the project starts with. Each of these is a stub, a code name or an abbreviation, so the rule takes each one:

| Entry of `_PLACEHOLDERS` | Decision | Reason |
| --- | --- | --- |
| `x`, `y`, `xx`, `xxx`, `foo`, `bar` | lead word | A code name, never the first word of a sentence about the item. |
| `tbd`, `todo`, `wip`, `fixme` | lead word | The word itself declares a stub, also with text after it (`TODO: run the script`). |
| `placeholder` | lead word | The stub of the issue, `Placeholder reason.` and `Placeholder with different words.` |
| `lorem ipsum` | lead word `lorem` | A stub with filler text after it (`Lorem ipsum dolor sit amet`). |
| `n/a`, `na` | lead word | A short refusal of the task, never a sentence. |
| `placeholder not final` | covered by the lead word `placeholder` | The first word is `placeholder`, so the entry needs no place in either table. |

`_PLACEHOLDERS` keeps the 14 entries that a real sentence of the project starts with. Each of these stays a placeholder only when the whole text is the entry, and it is allowlisted for the first-word rule because a sentence can start with it:

| Entry of `_PLACEHOLDERS` | Decision | Reason |
| --- | --- | --- |
| `draft` | exact only | `Draft the release notes` is a real text of `tests/roadmap/test_roadmap_pull_form.py:129`. |
| `ignore` | exact only | `Ignore the pending items` is a real text of `tests/roadmap/test_roadmap_pull_form.py:130`. |
| `pending` | exact only | The tasks and waits of the project start with `Pending a person:` and `Pending an agent:`. |
| `test` | exact only | `Test results show a pass.` |
| `none` | exact only | `None of the tests pass.` |
| `nothing` | exact only | `Nothing in the body names the path.` |
| `summary`, `description`, `title`, `body`, `why`, `text` | exact only | The name of a section or of a field can open a sentence, such as `Summary of the change:`. |
| `probe` | exact only | `Probe the endpoint returns 200.` |
| `temporary` | exact only | `Temporary workaround for the failing check.` |

No entry is removed from the rule: each of the 29 is refused when the whole text is the entry, and 15 of them are refused from their first word on.

### D3: The two tables are module-level constants beside the rule

`_PLACEHOLDER_LEAD_WORDS` is a `Final[frozenset[str]]` beside `_PLACEHOLDERS` in `src/devops_cli/roadmap/pull_form.py`, as CONTRIBUTING asks for a table that classifies values. Its comment names #12038 and the rule: a text that starts with one of these words is a stub, whatever follows the word. `_PLACEHOLDERS` loses the 15 entries that the first-word table covers.

## Rejected alternatives

- **Check only in the judge of refine.** The judge runs after the schema check and it is a review by a model: the record of the incident holds `refine.judge: approved` for the reply `Placeholder reason.`, so the judge does not refuse such a stub. The module docstring of `refine_judge.py` states that the review is a model and is no security control (`src/devops_cli/roadmap/refine/refine_judge.py:17-18`). A refusal of the judge also keeps the item New and fails the refine round (`openspec/specs/roadmap-refine/review/spec.md:9`), which is not the route that a placeholder reply takes: it goes back to the model once and writes nothing (`src/devops_cli/roadmap/refine/refine.py:772-812`).
- **Add the two texts of the issue to the fixed list.** The issue states that the next stub has different words, and `Placeholder with different words.` is one of them. A list of whole texts refuses neither.
- **Test the first word against all 29 entries of `_PLACEHOLDERS`.** `tests/roadmap/test_roadmap_pull_form.py:122-135` holds the real texts `Draft the release notes` and `Ignore the pending items`, which start with `draft` and `ignore`, so the rule over all 29 entries refuses 2 real texts that a test of the repository holds as valid. `None of the tests pass.` is a real evidence text. So 14 words stay exact-match only (D2).
- **Reject a text that holds a placeholder word in any position.** `The placeholder of the template stays in the body.` is the valid text of the issue, and it holds the word. A rule over any position refuses it.
- **Compare the whole text with a regular expression of the leads.** A regular expression of 14 literal leads in one pattern needs escaping of `n/a` and a group for the word boundary of `na` and `x`, and it reads less than two tables. `_first_word` reuses `_PLACEHOLDER_EDGES`, which the exact rule already uses.

## Risks / Trade-offs

- A real text that starts with one of the 14 lead words is now refused, such as `Placeholder text in the template stays.` (the plan-run probe gave `True`). The model gets the schema error `placeholder_text` and writes the sentence again, so the item waits one model call and keeps its record. A lead word of `_PLACEHOLDERS` that no table holds would do the same, so D2 lists a reason for each of the 14.
- The stage body check of `src/devops_cli/roadmap/implement/implement_pull.py:219` and the repair evidence check of `src/devops_cli/roadmap/repair.py:151` call the same `is_placeholder`, so they take the rule too. A stage plan body that starts with `Placeholder reason.` is refused at stage, which is correct for the same reason as in refine.

## Open Questions

None.
