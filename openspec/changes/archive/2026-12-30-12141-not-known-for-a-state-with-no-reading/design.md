# Design

## Decisions

- **The value decides the state of a tile.** One function gives "Not known" to each tile with the value `-`, and one template macro draws each band of tiles. A new tile gets the rule with no code of its own.
- **An unlisted state word is "Not known".** `status_mark_key` and `format_status` gave "Info" before, which says that the state is known. "low sample" is also "Not known", because C9 gives no verdict for it.
- **A summary state has one order.** The worst known state comes first. Then "Not known" comes before "OK", so one missing reading that can change the state prevents "OK" and does not hide a failure. A reading that cannot change the state is named in the sentence only.
- **One function tells if a source answered.** The tiles and the sentences read a number with the same functions. Two sets of functions gave 0 closed issues in a tile and an unknown number in the sentence below it.
- **A check that is partly met is "Warn".** It is not met in full, and the page counts it.
- **An empty answer is a reading.** A source that answered with no row gives 0 and "OK". Only a source that did not answer gives "Not known".
- **An entity has one color in each chart.** Closed issues, merged pull requests and opened issues have `cat1`, `cat2` and `cat3`. Commits are the neutral context of the trend chart.
- **One series uses the text color.** C7 names it, so the renderer sets it and a chart names no color.
- **A bar label has a halo.** A label in the text color on a bar in the text color cannot be read. C8 gives the halo of 3 px.
- **`cat4` to `cat6` stay in `theme.ts`.** A stored page of an earlier version names them.

## Rejected alternatives

- **A `None` check at each tile.** The page had this form, and 5 tiles missed it.
- **A series "Other" that adds commits to issues.** The sum of two units has no meaning.
- **More than 3 colors for the failure classes.** C7 permits 3. The source keeps the 3 largest classes of each job, and the caption says so.
