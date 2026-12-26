# Design: #11642

## Context

The rules in `_SECRET_PATTERNS_DATA` and `_SECRET_PATTERNS_CODE` run first, and the rules for names (`_mask_named_values`) run last, so the label of a known format stays. One of the first rules reads `password: value` and `token: value` with no name before the word. It takes a bracket and the name of another credential as a part of the value.

## Decisions

- **After another word than a password word, the shape of the item decides.** `_has_a_token_shape` finds the names of keys and words. A path of words, such as `repos/octo/repo/actions/secrets/NAME`, has the shape of a token, so `_WORD_PATH_RE` leaves it out. The first item on the line of the name keeps the rule for one value.
- **The older rule keeps the bracket.** `password: [a, b]` becomes `password=[<masked-password>, b]`, and then the rule for a list finds the next item. This holds only for a value with no closing bracket and a comma after it, so a password that starts with `[` stays masked whole.
- **A rule before all others masks the value of the second name.** After the older rule, `password=<masked-password> value` holds no name for the value. `_mask_inner_values` masks the value and nothing else, and the other rules decide on the text before it. In `password: my-secret: login failed`, the text `my-secret:` can be the password, and it stays masked.
- **A value that holds a third name stays for the other rules.** A mask on that value would hide the name, and the credential after it would stay visible.
- **Two names in a URL stay for the rule for a URL.** That rule reads the whole URL. A mask on a part of it would show the rest of a password that holds a quote mark or a comma.
- **The cost is 9 % of the time.** All rules on the 22,748 tracked text files need 78.9 seconds of processor time, and 72.1 seconds before this change and #11540. The time grows with the length of the text and not faster.

## Rejected alternatives

- **Read the name of the next credential as no value of `password`**, as after `passwords` (#11540). Then `DB_PASSWORD=my-secret: rotated-now` shows the password `my-secret:`, which `main` masks.
- **Run the rules for names first.** Then `API_KEY=` before an OpenAI key gets the label `<masked-api-key>` and loses the label of the known format.

## Limits

- After a word that is no password word, an item that is made of words stays visible, such as the second item of `{"secret":["correct-horse","battery-staple-long"]}`.
- In a list after two names, as in `password: api_key: ["a", "b"]`, the items stay visible, as on `main`: the older rule masks the second name.
- A URL with no user after two names, as in `password: webhook_secret: https://hooks.example.com/...`, stays visible, as on `main`.
- The items of a YAML list with `-`, and the items after an object or a list inside of the list, stay visible.
