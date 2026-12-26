# Design

## Decisions

### The first text is a line-window chunk

`_chunk_line_window` already chunks a Markdown file with no heading. The text before the first heading gets the same treatment, so a long introduction is split at the token limit, and blank lines at its ends are in no chunk.

### A first text with no word goes into the first section

CommonMark reads `---`, two fields and `---` as a rule and a heading, so the fields are a section and only the opening `---` is before it. 111 files of this repository have this form. A chunk of its own would put 111 equal points in the store that say nothing. The first section starts at the first line that is not blank instead. For a file that starts with a heading, that line is the heading, so its chunks stay as they are.

## Rejected alternatives

- **Give each first text its own chunk.** It gives 111 chunks with the text `---` in this repository.
- **Leave out a first text with no word.** The line is then in no chunk, and #11692 asks for each line that is not empty.
- **Parse front matter with a plugin.** `mdit-py-plugins` can make one token of front matter. The first chunk of the 111 files would then lose its heading, and the change needs one more dependency.
