## ADDED Requirements

### Requirement: Each line series has its dash pattern
The trend chart "Delivery volume trend across review windows" SHALL give each colored series the
dash pattern at its index in `SERIES_DASHES`, as it gives each entity its color. The neutral
`git.commits` series SHALL carry no dash pattern of its own. A chart with 1 series SHALL carry no
dash pattern.

#### Scenario: Four trend lines
- **WHEN** `build_metrics_charts` builds the trend chart of the closed issues, the merged pull
  requests, the opened issues and the commits
- **THEN** the closed issues have the dash `[]`, the merged pull requests have `[6, 3]` and the
  opened issues have `[8, 3, 2, 3]`, and the commits have no `dash`

#### Scenario: One trend line
- **WHEN** the trend chart has no reading of any metric except the commits
- **THEN** its only dataset has no `dash`

### Requirement: The line chart draws the dash pattern of each series
The web chart renderer SHALL set `borderDash` of each line dataset from the dash pattern of its
series, and SHALL draw a solid line for a series with no dash pattern.

#### Scenario: Four trend lines in a browser
- **WHEN** a browser opens a review page whose trend chart has the 4 series
- **THEN** the `borderDash` of the merged pull requests is `[6, 3]`, the one of the opened issues is
  `[8, 3, 2, 3]`, and the ones of the closed issues and the commits are empty

#### Scenario: One trend line in a browser
- **WHEN** a browser opens a review page whose trend chart has 1 series
- **THEN** its dataset has an empty `borderDash`

### Requirement: The legend of a line chart shows a line of the dash pattern of each series
The legend of a line chart SHALL show a line swatch in the color and with the dash pattern of the
series, in place of the box swatch of the other chart kinds.

#### Scenario: Four trend lines in a browser
- **WHEN** a browser opens a review page whose trend chart has the 4 series
- **THEN** the legend item of each series has the point style `line` and the `lineDash` of its
  dataset

### Requirement: Each line series has its name at the end of its line
A line chart of the review page with 2 or more series SHALL draw the name of each series in the text
color at the end of its line, to the right of the last point of the line that has a value, so the
name is visible in a picture with no color. The label SHALL stay inside the canvas. Labels that would
overlap SHALL be placed one below the other, in the order of the lines. A line chart with 1 series
SHALL have no such label.

#### Scenario: Four trend lines in a browser
- **WHEN** a browser opens a review page whose trend chart has the 4 series
- **THEN** the name of each series is drawn in the text color to the right of its last point, and the
  end of each label is inside the canvas

#### Scenario: Three lines end near each other
- **WHEN** the last values of 3 series are 174, 171 and 168
- **THEN** their names are in this order from top to bottom, with one row for each name

#### Scenario: One line
- **WHEN** a line chart has 1 series
- **THEN** no name is drawn at the end of the line, and the plot keeps its full width

#### Scenario: Two lines end with the same value
- **WHEN** 2 series of a line chart have the same last value
- **THEN** both names are drawn at different heights, and neither name hides the other
