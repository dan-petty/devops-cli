# Design

## Decisions

- **The outline is outside by default.** The rule `:focus-visible` of the map sets the offset of 2 px. An outside outline covers no part of a link or a button. This applies to a number of one digit, a link with only an icon and a link that holds a button.
- **The offset has no `!important`.** Upstream removes the outline with `!important`, so the outline of the map needs it. Upstream sets an offset for links in three rules: the sidebar items and the row links of two tables. Each is -2 px. The rule of #11062 replaced these offsets, and the row link lost its left and right sides in the virtual list. The map now sets only the outline there, so the offset of upstream applies.
- **Three selectors have an inside outline.** They are the links of the status panel, the breadcrumbs and the application links of the resources table. A parent hides its overflow and cuts an outside outline, and upstream gives these links no offset. With -2 px, each shows its four sides.
- **The cost of an inside outline is small.** In the status panel, the outline covers about 10 % of a link with a commit SHA. It covers more of a shorter link, for example 20 % of `main`. It covers no text of a breadcrumb, because upstream gives that link a padding of 4 px. In the sidebar, it covers 2 % or less of an icon.
- **A name of one character has the highest cost.** In the resources table, the outline covers 4 % of the name "guestbook". It covers 11 % to 90 % of a name of one character, and the value depends on the character. The lowest value is for "7" and the highest is for "j".
- **The open item of the sidebar keeps its colors.** The outline covers the left mark of the item while the item has the focus. The phosphor color of the text and the icon, and the ground, stay.
- **A focused button has `z-index: 1`.** The next button of the toolbar is 2 px away, and it covered the right side. `z-index` applies to an `.argo-button`, because upstream positions it, and to a button in a flex box.
- **One rule for the label of a focused field.** The rule has the specificity (0,4,2), so the order of the styles has no effect. It replaces the rule for `.login`.

## Limits

These states are the same as before this change:

- The link of the banner is in a box with the height of its text, so no side shows. An inside outline has 2.25:1 in the light theme and 1.33:1 in the dark theme on the upstream ground of the banner.
- A link that is longer than its table cell shows no right side. An example is a long URL in the table of the repositories.
- The menu button of a row touches the edge of the table in the resources table, the resource list and the virtual list of applications. The page cuts the right side of its outline. An inside outline has 1.3:1 on the upstream ground of the button in the dark theme.
- Between two filled buttons of the toolbar, the outline has the color of the next button. The gap of 2 px next to the focused button stays visible.

Upstream gives its own label colors to the fields in a source block of a new application and to the revision fields. Its rules are stronger than the rule of the map. These labels have 11.04:1 or more, and 5.65:1 or more while the field has the focus.

## Rejected alternatives

- **An inside outline for each link, and a list of exceptions.** The inside outline covers 24 % to 74 % of a number with one digit. It covers 59 % to 76 % of an icon. The button in a link hides it. The list of exceptions had four selectors, and three more were necessary. A link that such a list does not hold is worse than before this change. A link that the list of this design does not hold is the same as before.
- **An offset of -1 px for the cut links.** It covers less of the text. But the browser rounds the width down at a zoom of 90 %, and then the revision link shows 1 of 4 sides. With -2 px it shows the four sides.
- **A parent that shows its overflow while it holds the focus.** The parent of the revision link shortens a long branch name with `text-overflow: ellipsis`. A visible overflow shows the full name over the next column while the link has the focus.
