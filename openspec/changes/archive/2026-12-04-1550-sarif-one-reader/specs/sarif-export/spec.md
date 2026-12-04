## ADDED Requirements

### Requirement: The writer percent-encodes the path of each location
`to_sarif` SHALL write the path of a finding as a URI reference, with each character other than an unreserved character and `/` percent-encoded, and `from_sarif` SHALL read the same path back.

#### Scenario: A path holds a space and an at sign
- **WHEN** `to_sarif` writes a finding at `node_modules/@types/a b.ts` and `from_sarif` reads the document
- **THEN** the URI of the location is `node_modules/%40types/a%20b.ts` and the path of the finding is `node_modules/@types/a b.ts`
