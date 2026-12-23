# Design

## Decisions

- **One set of rules for the buttons.** The rules of the login page lose the scope `.login` and apply to each page. The prefix `body` makes them stronger than the upstream rules, so the order of the styles has no effect.
- **The ground of a button state has `!important`.** Upstream has `!important` on the ground of the chat link and of the clear buttons of the filters. Without it, the dark text of the map is on a dark ground.
- **A split button and a clear button are filled at rest too.** On `main`, a split button has 3.99:1 in both themes. A clear button has 1.04:1 in the dark theme, because the map changes its text and upstream its ground.
- **The rule for plain links names the surfaces.** They are a paragraph, a form row, a white box, a sliding panel, a table row, a node of the tree, the page links, an empty page and a menu.
- **`:where` keeps the specificity of the link rule low.** The rule has (0,1,2). It wins against `a:hover, a:focus` of upstream in each order of the styles. It is weaker than the rules for a tab, a table cell and the name in a row, so these keep their colors.
- **Links with an upstream color at rest have one rule.** The breadcrumbs and the application links have 3.08:1 in the light theme and 4.17:1 in the dark theme at rest. The log out button has 2.27:1 in the light theme with the focus. Upstream also puts a light ground behind a breadcrumb under the pointer.
- **A menu has the ground of the page.** Upstream makes a menu white in both themes, because it is a child of the body. Its items have 4.15:1, and a link in it has 1.94:1 in the dark theme. No menu of Argo CD v3.6.6 holds a link, but an extension can add one.
- **A line shows the edge of a menu.** The shadow of upstream does not show on a dark page. The line has `color.border-strong`, and the line between two items has `color.border`.

## Limits

These texts and icons stay as on `main`, and each is under 4.5:1 in one state or more. The values are samples from the measured pages.

| Part | Light | Dark |
| :--- | :--- | :--- |
| Status link at rest, by status | 2.38:1 to 3.04:1 | 4.22:1 (failed) |
| Revision link with no status color, focus or pointer | 3.08:1 | 4.17:1 |
| Link of the page banner | 3.64:1 | 3.64:1 |
| Link of the information banner of the clusters | 2.40:1 | 2.40:1 |
| Open tab | 2.27:1 | 5.65:1 |
| Other tab | 4.15:1 | 4.5:1 or more |
| Number of the open page | 11.04:1 | 1.66:1 |
| Disabled page link | 2.59:1 | 7.06:1 |
| Disabled filled button | 2.81:1 | 2.81:1 |
| Disabled outlined button under the pointer | 7.43:1 | 1.73:1 |
| Button with no style at rest, for example the menu button of a row | 3.08:1 | 4.17:1 |
| Button for more status details, at rest | 4.15:1 | 3.09:1 |
| Icon button of the tree, at rest | 3.99:1 or 4.15:1 | 3.09:1 or 3.99:1 |
| Icon button of the tree under the pointer | 2.81:1 | 2.81:1 |
| Icon button of the tree that is on, under the pointer | 2.49:1 | 2.49:1 |
| Star of a favorite | 2.59:1 | 4.96:1 |
| Close button of a sliding panel under the pointer | 2.05:1 | 2.05:1 |

The status links, the notices and the banners have a color that gives information, so the map does not change it.

## Rejected alternatives

- **A rule for each link in these states.** `a:is(:hover, :focus)` makes notices, the page banner, breadcrumbs and menu links worse in the dark theme. A notice drops from 4.94:1 to 1.50:1.
- **An exception for each of those links.** The list had six upstream names. A link that such a list does not hold is worse than before. A link that a list of surfaces does not hold is the same as before.
- **A color only for the links of a menu.** No token is dark in both themes, so a link on the white ground of upstream cannot have 4.5:1 in the dark theme.
