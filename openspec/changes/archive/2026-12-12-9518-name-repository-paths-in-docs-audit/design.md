# Design

## Decisions

- **rumdl with no config file.** `--no-config --enable MD038,MD051,MD057` gives the rules of #4899 and leaves the paths relative to the clone. A clone with a Markdown config gets no option, so rumdl reads that config.

## Rejected alternatives

- **Keep the fallback config and strip a `repo/` prefix.** It fixes the symptom and keeps a file write in the parent of the clone. `--no-config` gives the paths of the clone with no file.
