# Design

## Decisions

- **The outline of a link is inside the link.** The styles of Argo CD v3.6.6 hide or scroll the overflow in 100 rules. One of them is `.argo-table-list__row .columns`, the parent of each link in a table. Upstream gives its row links and its sidebar links an offset of -2 px. The map now does this for each link.
- **The cost on a text link is small.** With the offset of -2 px, the outline covers 3 % to 17 % of the pixels of a word of four letters or more. These pixels are on the first and the last letter, and the short link "link" has the largest value. The word stays readable, and this occurs only while the link has the focus. In a parent that hides its overflow, no outline outside the text can show.
- **A link in a detail row keeps the outline outside.** The number of applications of a project and of a cluster is a link in such a row. An inside outline covers 24 % to 74 % of one digit, and the digit is not readable. The parents of this link do not cut an outline. This is measured at five page widths from 700 px to 1920 px, with text of one letter and with text of five lines. At the left edge, the outline uses the 4 px that upstream gives to the column.
- **The open item of the sidebar keeps its mark.** The outline covers the left border of the item. The phosphor color of the text and the icon, and the ground, stay.
- **A button keeps the outline outside.** A filled button has `color.accent` as its ground, and `color.focus` has 1:1 on it. An outline inside such a button does not show. The offset of 2 px puts the ground of the page between the button and the outline.
- **Two selectors are for a button or an image in the markup of a link.** The user information page has links with the class `.argo-button` and the look of a button. The single sign-on link and the fullscreen link of the pod log hold a filled button, and the footer link of the login page holds an image. This content covers an outline inside the link. So `a:has(.argo-button, img)` keeps it outside, with no name of a page.
- **A focused button has `z-index: 1`.** The next button of the toolbar is 2 px away, and it covered the right side. `z-index` applies to an `.argo-button`, because upstream positions it, and to a button in a flex box.
- **One rule for the label of a focused field.** The rule has the specificity (0,4,2), so the order of the styles has no effect. It replaces the rule for `.login`.

## Limits

The menu button of a row in the resources table and in the virtual list of applications touches the edge of the table. The page cuts the right side of its outline, and the other three sides show. An outline inside that button has 1.3:1 on the upstream ground of the button in the dark theme.

The link in the column Application of the resources table is in a parent that hides its overflow. So its outline is inside. The link has the size of the cell, and only the left side of the outline covers text. For an application name of one letter, this is up to 28 % of the letter.

Upstream gives its own label colors to the fields in a source block of a new application and to the revision fields. Its rules are stronger than the rule of the map. These labels have 11.04:1 or more, and 5.65:1 or more while the field has the focus.

## Rejected alternatives

- **A list of the upstream parts that cut an outline.** The review of #11062 found 5 such links. The compiled styles hold 100 rules that can cut an outline. The list becomes incomplete with a new version of Argo CD, and then an outline is absent again with no message.
- **An offset of -1 px for each link.** It covers 0 % to 4 % of the text. But the browser rounds the width down at a zoom of 90 %, and then the revision link shows 1 of 4 sides. With -2 px it shows the four sides.
- **An outline inside each button.** The filled button of the login page then shows no focus, because the outline and the ground have the same color.
- **A parent that shows its overflow while it holds the focus.** The parent of the revision link shortens a long branch name with `text-overflow: ellipsis`. A visible overflow shows the full name over the next column while the link has the focus.
