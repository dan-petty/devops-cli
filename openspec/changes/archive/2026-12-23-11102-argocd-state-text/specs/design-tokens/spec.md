## ADDED Requirements

### Requirement: Argo CD buttons are readable in each state

The Argo CD map SHALL give each button `color.bg` on `color.accent` with the focus, and `color.bg` on `color.fg` under the pointer. A filled button, a split button and a clear button of the filters SHALL have `color.bg` on `color.accent` at rest. The focus and the pointer SHALL NOT change the ground of a disabled button.

#### Scenario: Text of each button in each state
- **WHEN** a browser test puts the focus on each kind of button, puts the pointer on it and presses it, in each theme, with the bundle before and after the styles of Argo CD
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more
- **AND** at rest the same is true with the bundle after the styles of Argo CD
- **AND** the menu button of a row and the chat link keep the upstream colors at rest

### Requirement: Argo CD links are readable in each state

A plain link of Argo CD SHALL have `color.accent` in each state. The rule SHALL name the surfaces that hold plain links. A breadcrumb, the log out button and a link to an application SHALL have `color.accent` in each state. The items of the sidebar, the status links, the notices, the banners, the tabs and the table cells SHALL keep their colors.

#### Scenario: Text of each link in each state
- **WHEN** the browser test does the same with a link in a paragraph, a form row, a white box, a sliding panel, a table row, a tree node, the page links, an empty page and a menu, and with the other links of the requirement
- **THEN** the text has `color.accent`, and the contrast is 4.5:1 or more

#### Scenario: Parts with colors of their own
- **WHEN** the browser test puts the focus and the pointer on two sidebar items, a notice, a status link, a tab, a table cell and a disabled split button
- **THEN** the colors of each part are the same as at rest

### Requirement: Argo CD menus follow the theme

A menu of Argo CD SHALL have `color.bg` with a line of `color.border-strong` around it, and lines of `color.border` between its items. An item SHALL have `color.fg`, and a disabled item `color.fg-muted`. The ground of an item with the focus or under the pointer SHALL be `color.surface`.

#### Scenario: Text of each menu item in each state
- **WHEN** the browser test does the same with an item, a disabled item, an item of the application menu and the label of a filter
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more

#### Scenario: Lines of a menu
- **WHEN** a browser test opens a menu in each theme
- **THEN** the line around it has `color.border-strong`, and the line below an item and below a disabled item has `color.border`
