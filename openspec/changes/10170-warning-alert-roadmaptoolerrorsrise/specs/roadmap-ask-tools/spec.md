# Spec Delta

## MODIFIED Requirements

### Requirement: An expired answer refreshes once
`research_lookup` MUST make one `web_search` call and fetch the first hit that gives a page, and store the fetched page through `ResearchStore.upsert`, when no live page matches or the stored page is expired.

#### Scenario: An expired record causes one web call
- **WHEN** `ResearchStore` holds a page for the question with an expiry in the past and the first hit gives a page
- **THEN** the run makes one `web_search` call and one page fetch, and `ResearchStore` holds one point for the fetched `source_url` with the new `fetch_date` and `expiry`

## ADDED Requirements

### Requirement: A hit with no page tries the next search hit
`research_lookup` SHALL try the hits that `web_search` returned in order and SHALL stop at the first hit whose page is read. It SHALL make no more page fetch attempts than the number of hits that the search returned. A hit with no page SHALL continue to the next hit.

#### Scenario: First page is refused
- **WHEN** a fake search returns three hits, the first page fetch is refused, and the second page returns text
- **THEN** `research_lookup` returns the framed text of the second page with outcome `ok`, and it makes no page fetch attempt for the third hit

#### Scenario: A page has no text
- **WHEN** a fake search returns two hits, the first page has no text, and the second page returns text
- **THEN** `research_lookup` returns the framed text of the second page with outcome `ok`

### Requirement: No page read returns the last attempt outcome
When no hit gives a page, `research_lookup` SHALL return the outcome of the last page fetch attempt and SHALL store nothing. It SHALL record that outcome as the tool outcome. The loop SHALL stop when the per-run page fetch limit is reached, and SHALL return the outcome of the last attempt that made a request.

#### Scenario: Every page fails
- **WHEN** a fake search returns three hits and every page fetch fails with an error
- **THEN** `research_lookup` returns the error answer of the third attempt with outcome `error`, and it stores no page

#### Scenario: Every page is refused
- **WHEN** a fake search returns two hits and every page fetch is refused
- **THEN** `research_lookup` returns the refused answer of the second attempt with outcome `error` and error class `refused`, and it stores no page

#### Scenario: The page fetch limit is reached
- **WHEN** a fake search returns five hits, the per-run page fetch limit is 3, and every page fetch fails with an error
- **THEN** `research_lookup` makes no page fetch attempt for the fourth and fifth hits, it returns the error answer of the third attempt with outcome `error`, and it records no `limit` outcome
