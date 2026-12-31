# Spec Delta

## ADDED Requirements

### Requirement: A long paragraph gives each image a raw GitHub address
When the Zensical stage rewrites a relative image destination in a paragraph of nine or more images, the stage SHALL give each such image a `/raw/` address at the build commit and SHALL NOT give it a `/blob/` address.

#### Scenario: Paragraphs with nine, twelve and twenty images
- **WHEN** `stage_site()` runs on a repository whose home page holds separate paragraphs of 9, 12 and 20 relative images that point to files outside the site
- **THEN** each image destination in the staged files is a GitHub `/raw/` address at the build commit

### Requirement: An escaped exclamation mark before a link keeps the link
When a relative link destination follows an escaped exclamation mark, the Zensical stage SHALL give it a `/blob/` address at the build commit and SHALL NOT give it a `/raw/` address.

#### Scenario: Escaped exclamation before a link
- **WHEN** `stage_site()` runs on a repository whose home page holds `\![terms](src/terms.md)` and the file exists outside the site
- **THEN** the staged page holds a GitHub `/blob/` address for `src/terms.md`
