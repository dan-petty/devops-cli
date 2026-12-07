# Design

## Decisions

### Stdout by default

A read command prints on stdout. `-` is a way to say it, as clig.dev asks.

### Keep the file path rules

`--output <path>` keeps the path check, because a file write into a place outside the work tree stays refused.

## Rejected alternatives

- Keep the file default and only name it in the help. Rejected: a read command still writes a file into the work tree.
