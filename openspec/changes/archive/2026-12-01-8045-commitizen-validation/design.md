# Design

## Decisions

- **commitizen only checks.** release-please stays the release tool, so `[tool.commitizen]` holds no version provider and no changelog setting.
- **Default types, no scope list.** `cz_conventional_commits` accepts its own types and any scope without a space.
- **The length limit is a flag.** The two hooks and the CI job give `--message-length-limit 72`. `CONST_COMMIT_SUBJECT_MAX_CHARS` gives the generators the same number.
- **CI turns the allowed prefixes off.** The hooks keep the default prefixes of commitizen (`Merge`, `Revert`, `fixup!` and others), because git writes such messages. The title check gives `--allowed-prefixes` with no value, because release-please drops a title with such a prefix.
- **`commitizen-branch` reads `origin/main..$PRE_COMMIT_TO_REF`.** The hook `branch-current` fetches `main` before it.
- **A generator fits its output.** A delivery title takes the summary of the plan when it fits, else the summary of the issue, and loses its scope when it is still too long. A commit message of a job with a long first line gets a short first line, and keeps the whole message as its body. The implement job stops an item whose title has no Conventional Commit type or does not fit, as before.
- **The release check also refuses an unlisted type.** commitizen accepts `bump`, and `release-please-config.json` does not list it, so such a title ships no release. The check now refuses a hidden or unlisted type that changes runtime code. The config file is a render of the repository template, so the rule changes in the code and not in the config.
- **A test imports no commitizen.** `import commitizen` runs `logging.config.dictConfig` with `disable_existing_loggers`, which turns off each logger of the process.
- **The closing keyword guard moves to the builder.** `build_body` refuses a second closing reference, so the open row and `devops pr describe` keep the guard that the removed body checks held.

## Rejected alternatives

- **The key `message_length_limit` of `[tool.commitizen]`**: `cz check -m` accepted a first line of 73 characters with the key and no flag (commitizen 4.20.1).
- **The upstream range of `commitizen-branch`**: after a rebase it holds the commits of `main`, and a squash subject adds the suffix `(#<number>)` to a title of up to 72 characters.
- **`cz_customize` with a pattern of its own**: the documents of commitizen say that it can change in the next major release, and the decision takes the default types.
- **Parsing titles with commitizen**: `schema_pattern` of `ConventionalCommitsCz` has no named group, and its `commit_parser` covers only `feat`, `fix`, `refactor`, `perf` and `BREAKING CHANGE`. A runtime dependency and a second regular expression would be larger than `commit_title.py`.
- **A custom check in place of each removed rule**: the decision forbids it.
