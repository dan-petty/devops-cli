# Design

## Decisions

- **The library is a script element of the page, after the bundle.** Deferred scripts run in the order of the page, so the bundle sets the theme and mounts the search field first, and waits for the `load` event of the library. The bundle finds the script by the id `docs-site-mermaid`. A page with no fence has no such script.
- **The bundle moves the code block, and the build does not.** The HTML of the page holds the code block at its place, so a reader without scripts sees it. The bundle replaces it only when it holds the drawing.
- **The font is `fontFamily` of the config, not of `themeVariables`.** A sequence diagram measures its text with `cnf.fontFamily` (`sequenceDiagram-*.mjs:3825` of Mermaid 12.4.1). With the theme variable alone, diagram 2 of `docs/SDLC` was 3603 px or 3850 px wide, as the fonts loaded. With the config key it is 3266 px in each of 9 loads with a font delay of 0 to 3 seconds.
- **`look` is `classic`.** The default of Mermaid 12 is `neo`, which draws a shadow behind each node. `docs/DESIGN.md` allows no shadow.
- **The scheme check changes the scheme of the browser on the open page.** One load for each page then proves the light drawing, the dark drawing and the change.

## Rejected alternatives

- **A drawing that shrinks to the width of its box** (`useMaxWidth`, the default). Diagram 2 of `docs/SDLC` is 3266 px wide, so its 16 px text would be 4 px at a window of 1280 px and 2 px at 400 px. `docs/DESIGN.md` allows no text under 12 px, and lets a chart scroll in its own box.
- **A shadow root around each drawing, as the Zensical theme does.** The labels need no guard: the style of Mermaid has the id of the drawing in each selector, and a browser test of the 19 diagrams found no label that is wider than its box.
- **The library before the bundle.** The stored theme and the search field would then wait for a file of 5.8 MB.
- **`mermaid.run()`.** It reads the source from the element that it draws into, so each new drawing needs the source in that element again, and the page would show it for a moment.
