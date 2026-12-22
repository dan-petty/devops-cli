# Spec Delta

## ADDED Requirements

### Requirement: The design spec names each part and each variant of the phosphor layer

The row of a component in the table "Components" of `docs/DESIGN.md` SHALL name each part (`__part`) and each variant (`--variant`) that `phosphor.css` holds for the component. The paragraph of the hero frame SHALL name each part of `phosphor-hero`.

#### Scenario: The stylesheet gets a part that the table does not name

- **WHEN** `phosphor.css` holds a selector with a part or a variant that the row of its component does not name
- **THEN** the test of `tests/design` fails and gives the component and the name

### Requirement: The phosphor layer holds the card head, the centered rule and the brand parts

`phosphor.css` SHALL hold `phosphor-card__head` and `phosphor-card__icon` (28 px, stroke in `color.accent`, line-art glow), the variant `phosphor-rule--center`, and `phosphor-menu__logo` (28 px) and `phosphor-menu__accent` (`color.accent`). Each 28 px SHALL be `calc(var(--space-6) + var(--space-1))`.

#### Scenario: Google Chrome draws the parts

- **WHEN** Google Chrome draws a card head, a centered rule and a brand with a logo
- **THEN** the icon and the logo are 28 px by 28 px, the title starts 12 px after the icon with no margin, and the middle of the kicker is the middle of the rule

### Requirement: A steps list can show the number of steps

The variant `phosphor-steps--total` SHALL show the counter and the total, such as `[01/03]`. It SHALL read the total from the custom property `--phosphor-steps-total`, which the page sets to a CSS string. A steps list with no variant SHALL keep the counter `[01]`.

#### Scenario: A page sets no total

- **WHEN** a steps list has no variant and the page sets no `--phosphor-steps-total`
- **THEN** each item shows its counter, such as `[01]`

#### Scenario: A page sets the total

- **WHEN** a steps list has the variant `--total` and `--phosphor-steps-total` is `"03"`
- **THEN** the content of the counter ends with `/03]`

### Requirement: The 88x31 button, the hero heading and the 404 panel have the sizes of the concept

`phosphor.css` SHALL give the mark of an 88x31 button a smallest width of 28 px and its text a largest width of 68 px, each with `box-sizing: border-box`. The text SHALL have `overflow-wrap: anywhere` and the button SHALL have `overflow: hidden`. The `h1` of a hero SHALL have a largest width of 9 times its font size. The screen panel of the 404 page SHALL have `padding-block: var(--space-12)`.

#### Scenario: Google Chrome draws an 88x31 button with two lines of text

- **WHEN** the text of the button is `platform team` and the page is 1280 px wide
- **THEN** the button is 31 px high, the mark is 28 px wide, the text is 68 px wide, the largest width of the hero `h1` is 518.4 px and the panel of the 404 page has 48 px above and below its text

#### Scenario: A word that is longer than a line of an 88x31 button stays in the button

- **WHEN** the text of the button is `observability`
- **THEN** the word breaks, no part of the text is to the right of the button, and the button cuts the text that goes past its box

### Requirement: The line art of a hero has parts for its colors and its filled shapes

`phosphor.css` SHALL hold `phosphor-hero__grid` (stroke `color.border`, `chart.stroke.grid`), `__muted` (stroke `color.fg-muted`), `__accent` (stroke `color.accent`), `__face` (fill `color.screen`), `__dot` (fill `color.phosphor`) and `__led` (fill `color.amber`). A face, a dot and a LED SHALL have no stroke.

#### Scenario: The parts read the token colors

- **WHEN** the test reads the declarations of the six parts
- **THEN** each stroke and each fill is the variable of its token, and the stroke of `__face`, `__dot` and `__led` is `none`
