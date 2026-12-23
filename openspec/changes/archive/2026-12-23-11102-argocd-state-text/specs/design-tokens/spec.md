## ADDED Requirements

### Requirement: Argo CD buttons are readable in each state

The Argo CD map SHALL give each enabled button of the class `argo-button` `color.bg` on `color.accent` with the focus. Under the pointer, it SHALL have `color.bg` on `color.fg`. A filled button and a clear button of the filters SHALL have `color.bg` on `color.accent` at rest. A pod log toggle that is on and a regex button with an invalid pattern SHALL keep the upstream colors in each state.

#### Scenario: Text of each button in each state
- **WHEN** a browser test puts the focus on each kind of button, puts the pointer on it and presses it
- **AND** it does this in each theme, with the bundle before and after the styles of Argo CD
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more
- **AND** at rest the same is true with the bundle after the styles of Argo CD
- **AND** the menu button of a row and the chat link keep the upstream colors at rest

#### Scenario: Buttons with upstream colors
- **WHEN** the browser test does the same with a pod log toggle that is on and a regex button with an invalid pattern
- **THEN** the colors of each button are the same as at rest

### Requirement: Argo CD split buttons are readable in each state

An enabled split button of Argo CD SHALL have `color.bg` on `color.accent` at rest and with the focus. Under the pointer, it SHALL have `color.bg` on `color.fg`. A half with the keyboard focus SHALL have a ring of `color.bg` on each side of its outline. A disabled split button SHALL keep the upstream colors in each state.

#### Scenario: Text of each half in each state
- **WHEN** the browser test does the same with each half of an enabled split button
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more

#### Scenario: Disabled split button
- **WHEN** the browser test does the same with each half of a disabled split button
- **THEN** the colors of each half are the same as at rest

#### Scenario: Focus outline between the halves
- **WHEN** a browser test puts the focus on each half, in each theme
- **THEN** the pixels show the outline on each side with a straight part, also on the side of the other half
- **AND** on each of these sides, the outline has 3:1 or more against a color next to it

### Requirement: Argo CD links are readable in each state

A plain link of Argo CD SHALL have `color.accent` in each state. The rule SHALL name the surfaces that hold plain links. A breadcrumb, the log out button and a link to an application SHALL have `color.accent` in each state. The items of the sidebar, the status links, the notices, the banners, the tabs and the table cells SHALL keep their colors.

#### Scenario: Text of each link in each state
- **WHEN** the browser test does the same with a plain link in each surface that the rule names
- **AND** it does the same with the breadcrumb, the log out button and the links to an application
- **THEN** the text has `color.accent`, and the contrast is 4.5:1 or more

#### Scenario: Links with colors of their own
- **WHEN** the browser test does the same with two sidebar items, a notice, a status link, a tab and a table cell
- **THEN** the colors of each link are the same as at rest

### Requirement: Argo CD menus follow the theme

A menu of Argo CD SHALL have `color.bg` with a line of `color.border-strong` around it, and lines of `color.border` between its items. An item SHALL have `color.fg`, and a disabled item `color.fg-muted`. The ground of an item with the focus or under the pointer SHALL be `color.surface`.

#### Scenario: Text of each menu item in each state
- **WHEN** the browser test does the same with an item, a disabled item, an item of the application menu and the label of a filter
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more

#### Scenario: Lines of a menu
- **WHEN** a browser test opens a menu in each theme
- **THEN** the line around it has `color.border-strong`, and the line below an item and below a disabled item has `color.border`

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
- **AND** it leaves out the split button, because its corners are round
- **THEN** its box has the same pixels with the outline and with a transparent outline

#### Scenario: Mouse click in the Argo CD layout
- **WHEN** the browser test clicks each of these links and buttons of the layout
- **THEN** the element, or the button that it holds, has the focus and no outline

#### Scenario: Form label in each order of the styles
- **WHEN** a browser test loads an upstream field and text area, with the bundle before, between and after the styles of Argo CD
- **THEN** in each theme, the label has `color.fg-muted` at rest and `color.accent` while its field has the focus, each with 4.5:1 or more
