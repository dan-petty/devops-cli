## MODIFIED Requirements

### Requirement: research_grep matches exact text and a pattern
`research_grep` SHALL match an exact term and a regular expression over the stored page text, and MUST return each matching line as `url:line:content`. A line matches when it holds the term and the pattern. A line SHALL hold at most 200 characters, cut around the match, and a long URL stays whole. The answer SHALL stop at the cap of the other tools and count the cut. The tool SHALL skip an expired row, give a page once and read at most 5 pages with a matching line.

#### Scenario: A regular expression over stored text
- **WHEN** the store holds two pages and the pattern matches one
- **THEN** `research_grep` returns the matching lines of the one page, each with its URL

#### Scenario: A page with many matches
- **WHEN** one stored page holds 400 lines that match the term
- **THEN** the answer holds lines of at most 200 characters, ends with the cut notice, stays near 8,000 characters and counts one cut

#### Scenario: A call with no term and no pattern
- **WHEN** `research_grep` runs with an empty term and an empty pattern
- **THEN** the answer is an error and the run keeps its count of research calls
