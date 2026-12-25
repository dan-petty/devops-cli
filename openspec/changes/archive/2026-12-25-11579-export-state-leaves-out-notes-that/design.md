# Design: #11579

## Context

`find_secret` runs the rules of `redact_text` and gives the first line that a rule changes. In output, one mask too many costs little. In the check of an export, it keeps a whole file out of the archive.

## Decisions

- **The exception is in the rule for `token`, not in the export.** Output and export then give the same answer, and the output of a command keeps the path that a person must open.
- **The words decide, not the slash.** A Base64 token can hold `/`. A word of a path has letters of one case, or one capital letter at its start, and digits only at its end. It has no more than 15 characters, so a run of 16 letters and digits is never a word. A path has two or more parts. A path that does not start with `/`, `~/` or `./` must end with the extension of a file, and Base64 has no dot.
- **A random token almost never has this form.** The calculated part of random tokens of letters and digits that match with a `/` at the start and one inside is 2 in 100 million for 20 characters, and 1 in 1,000,000 million for 32 characters.
- **The exception holds only after the word `token`.** A person can choose a path as a password, so after `password`, `passwords`, `pw` and the other password words a path stays masked.
- **No option includes a file that the command left out.** Such an option goes around the check, and the next export with the same command line then takes a real secret with it. The command names the file and the line. A person can read the file and copy it by hand. The help says so.

## Rejected alternatives

- **A list of allowed texts in `agent_state.py`.** It would repeat the rules of the sanitizer in a second place, and the output would still mask the path.
- **`gitleaks` as the check of the export.** It does not find a password that a person chose.
- **Each value with a slash is a path.** Then each Base64 token with a `/` passes the check.

## Limits

- A path with a part that has the shape of a token, such as a hash, stays masked.
- A token of small letters with fewer than 16 characters between two marks, as in `/api/tokens/abcdefghijkl`, can have the form of a word. Then it stays visible after `token`.
- A list of paths after `token`, such as `token: [docs/a.md]`, stays masked.
- A token that a person made of plain words with slashes, such as `/correct/Horse`, stays visible after `token`.
- A URL with a user name, and a name in capital letters after the word `secret`, still keep a note out of the archive.
