# Design: #11447

## Context

A text can hold a JSON key that ends with a credential name and a separator, such as `{"token=": [5]}`. The quote mark after the separator closes the key. A mask of the text after that mark breaks the document. In a line of a log, the same mark can open a value.

## Decisions

- **The item after the colon decides.** `_JSON_KEY_END` matches a colon and then a number, `true`, `false` or `null` with a comma or a closing bracket after it, an empty list or object, or the brackets before an item in quote marks. An item in quote marks needs no more, because a mark ends a bare value.

## Alternatives

- **Parse the text as JSON.** A log line is seldom a whole document, and the mask runs on each log record.

## Limits

- A value in quote marks that starts with a colon and a whole JSON item, such as `":5]`, stays, because a JSON key has the same form.
- `NaN` and `Infinity` are no JSON items. After a key that ends with a separator, they can be masked.
- In minified code, a call after a string that ends with a name, such as `t?"&access_token=":encode(e)`, can be masked.
- In a document inside a string, a line break or a tab next to the item is an escape and no white space. The rule then reads no whole item, and the mask can break the inner document. This needs a key that ends with a separator and no space after the colon.
- After a name with no quote marks, a value with no closing mark ends at its first space, also when it holds a second name.
