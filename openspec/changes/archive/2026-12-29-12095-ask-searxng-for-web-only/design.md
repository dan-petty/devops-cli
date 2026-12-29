# Design

## Decisions

- **Ask only `general`.** The web engine also finds pages of GitHub and arXiv, and it orders them by the whole query.
- **Rejected: sort the hits in the provider.** A score of SearXNG is the place of a hit in the list of its engine, so it does not show whether the hit fits the query. The hits of the other categories would also still hide a refusal.
- **Rejected: count a reply with only special hits as a refusal.** It needs a list of special engines in the code. With one category, the present check of an empty reply is sufficient.
- **One constant for one category.** The check reads the constant of the provider, so the two cannot differ.

## Risks

- `wikipedia` is in `general` and can give a result entry, for example a disambiguation page. Such a reply is not empty, so it hides a refusal. It is rare for the long queries of the jobs, and `searxng-check` fails on it.
