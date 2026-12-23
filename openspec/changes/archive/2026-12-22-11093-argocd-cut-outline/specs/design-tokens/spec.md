## MODIFIED Requirements

### Requirement: Argo CD layout pages show keyboard focus and readable form labels

The Argo CD map SHALL give each link and button with keyboard focus a solid outline of `color.focus`, outside by default. It SHALL be inside for row links and sidebar items, as in upstream. It SHALL also be inside for breadcrumbs, status panel links and application links of the resources table. A focused button SHALL be above the next button. A form label SHALL have `color.fg-muted`, and `color.accent` while its field has focus. Source and revision fields SHALL keep the upstream label colors.

#### Scenario: Focus outline in the Argo CD layout
- **WHEN** a browser test puts the focus on each kind of link and button of the layout, in each theme
- **THEN** the pixels of each side show the outline at its full width of 2 px, on 90 % or more of the length
- **AND** on each side, the outline has 3:1 or more against a color next to it
- **AND** the outline is inside for the breadcrumb, the link of the status panel and the application link of the resources table
- **AND** the links are the revision link, a row link, a breadcrumb, an application link, the sidebar items, a page link and a text link
- **AND** they also hold a link with one digit, a link with only an icon and a link that holds a button
- **AND** the buttons are a toolbar button with a disabled button after it, the log out button and a filled button

#### Scenario: Content of a link or button with an outside outline
- **WHEN** the browser test puts the focus on each link and button that has an outside outline, in each theme
- **THEN** its box has the same pixels with the outline and with a transparent outline

#### Scenario: Mouse click in the Argo CD layout
- **WHEN** the browser test clicks each of these links and buttons of the layout
- **THEN** the element, or the button that it holds, has the focus and no outline

#### Scenario: Form label in each order of the styles
- **WHEN** a browser test loads an upstream field and text area, with the bundle before, between and after the styles of Argo CD
- **THEN** in each theme, the label has `color.fg-muted` at rest and `color.accent` while its field has the focus, each with 4.5:1 or more
