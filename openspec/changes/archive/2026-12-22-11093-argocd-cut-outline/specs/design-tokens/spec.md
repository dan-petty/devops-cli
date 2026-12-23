## MODIFIED Requirements

### Requirement: Argo CD layout pages show keyboard focus and readable form labels

The Argo CD map SHALL give each link and button with the keyboard focus a solid outline of `color.focus`. The outline of a link SHALL be inside the link, so that no parent cuts it. The outline SHALL be outside for buttons, `.argo-button` links, links with a button or an image, and links in a detail row. The label of a form field SHALL have `color.fg-muted`, and `color.accent` while its field has the focus. The source and revision fields of an application SHALL keep the label colors of upstream.

#### Scenario: Focus outline and form-row label in the Argo CD layout
- **WHEN** a browser test puts the focus on each kind of link and button of the layout, and on each stop of the login page, in each theme
- **THEN** the pixels of each side show the outline at its full width of 2 px, on 90 % or more of the length
- **AND** on each side, the outline has 3:1 or more against a color next to it
- **AND** the stops hold the revision link, a row link, a breadcrumb, a sidebar item, a page link and a toolbar button with a disabled button after it
- **AND** they also hold a link with a button, a link with an image and a link in a detail row

#### Scenario: Number of one digit as a link in a detail row
- **WHEN** the browser test puts the focus on this link in each theme
- **THEN** its box has the same pixels with the outline and with a transparent outline

#### Scenario: Mouse click in the Argo CD layout
- **WHEN** the browser test clicks each of these links and buttons of the layout
- **THEN** the element, or the button that it holds, has the focus and no outline

#### Scenario: Form label in each order of the styles
- **WHEN** a browser test loads an upstream field and text area, with the bundle before, between and after the styles of Argo CD
- **THEN** in each theme, the label has `color.fg-muted` at rest and `color.accent` while its field has the focus, each with 4.5:1 or more
