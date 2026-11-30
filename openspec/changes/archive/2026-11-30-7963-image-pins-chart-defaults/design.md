# Design

## Decisions

- A value names a tag when it is the tag, a start of the tag before `-` (the Gitea chart adds `-rootless`), each with or with no leading `v`, or an image reference with that name and tag. A doubtful match asks for a digest.
- The check reads the value files that it gives `helm template`. The renderer reads no inline value of an Application, so an inline value names nothing.
- An image that any source names needs a digest, also when a chart chooses it elsewhere.

## Rejected alternatives

- Render each chart a second time with no values: some charts do not render so, and a value that turns on a feature adds default images.
- Accept every chart image: a value that overrides a tag would pass with no digest.
- `--managed` for each default: it hides the image from the registry check, and each caller keeps a list.
