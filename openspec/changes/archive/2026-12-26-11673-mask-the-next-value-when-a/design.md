# Design: #11673

## Decisions

- **The check of #11540 holds for each name.** `_NO_NEXT_VALUE` stops the value before a name whose separator and opening mark follow. The condition on `passwords` and `pw` goes away.
- **The mask covers the text up to the next name.** With the check alone, the rule for a value with no marks reads a cut value, and it ends at the first space. Then `my_secret='two words cut, api_key='value'` shows the word `words`, which `main` masks.
- **A mark before a comma, a closing bracket or the end of the text ends a value.** A line break can stand between them. So `{"api_key": "value my_secret=", "n": 1}` keeps one mask for the whole value, and the document stays valid JSON.
- **A cut value has 8 or more characters, as each other value does.** A token can end as a name does: in `api_key="s.<token>_pw=" next`, the text `s.` is no cut value. With fewer characters, the value needs its closing mark.
- **An escaped mark opens no value.** YAML writes a mark in a value as `''`, and a shell as `'\''`. So `api_key: 'Winter2024 my_secret=''Kx83Jd52Qv'' next'` keeps one mask.

## Rejected alternatives

- **No check for a name in quote marks.** A JSON value then needs no rule for the comma, but `"pw"='cut, db_password='value'` shows the second value.

## Limits

- When the value of the next name is a name in quote marks, as in `secret: 'one, token: 'access_token' = 'two'`, the last value stays visible. `main` shows it when the first value has its closing mark.
- The older rules for `password` and `token` alone still mask only the first word of a cut value, as on `main`.
- When a comma or a bracket starts the next value, as in `my_secret=',value'`, the mark closes the cut value, as on `main`.
