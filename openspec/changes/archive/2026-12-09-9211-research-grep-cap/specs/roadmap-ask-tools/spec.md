## MODIFIED Requirements

### Requirement: research_grep matches exact text and a pattern
`research_grep` SHALL match an exact term and a regular expression over the stored page text, and MUST return each matching line as `url:line:content`, cut to 200 characters around the match and cut to the cap of the other tools with the cut counted. The tool SHALL skip an expired row, give a page that two questions stored once, and read at most 5 pages. The tool SHALL answer with an error for a call that gives no term and no pattern, and for a pattern that is no regular expression.

#### Scenario: A regular expression over stored text
- **WHEN** the store holds two pages and the pattern matches one
- **THEN** `research_grep` returns the matching lines of the one page, each with its URL

#### Scenario: A page with many matches
- **WHEN** one stored page holds 400 lines that match the term
- **THEN** the answer holds lines of at most 200 characters, ends with the cut notice, stays near 8,000 characters and counts one cut

#### Scenario: A call with no term and no pattern
- **WHEN** `research_grep` runs with an empty term and an empty pattern
- **THEN** the answer is an error and the run keeps its count of research calls
