# Design

## The mark

The mark is `*(example)*` or `_(example)_`, placed after the code span. It has the same form as the `(target)` mark, and one regular expression, `_EXAMPLE_MARK_RE`, recognises both spellings next to `_TARGET_MARK_RE`.

## Rejected alternatives

- A fenced block for each example. Rejected: a fenced block in a prompt changes what the model reads in a larger way, and the rule already skips fenced spans for other reasons. Evidence: `_inline_code_spans` in `path_collector.py` skips every fenced line, so a fence would hide the whole example block from the rule as well.
- An HTML comment `<!-- example -->` before the span. Rejected: the rule reads the text after a span, so a comment before the span would need a second parser. Evidence: the `(target)` mark is read the same way, at `path_collector.py:146`.
- A separate file that lists the examples. Rejected: the list would drift from the prompt text. Evidence: the issue asks for a marker in the document.

## The skip applies to every check

The mark is read in `_inline_code_spans`, which the path, environment-variable, setting and flag checks all use. A span marked as an example is skipped by each of them, as a `(target)` span already is. The rule for env vars and flags checks prose and examples in the same way.

## Prompt text

The mark appears in the text that the model reads. It is a short italic label after the example, and it does not change the instruction that the example illustrates.
