# Design: #10937

The frame is markup and one stylesheet. `_render_page_html` writes the markup with the classes of `phosphor.css` and with classes that start with `docs-site`. `docs_site_css()` joins the token layers, `phosphor.css` and `css/docs-site.css`, and the build writes the text to `assets/design/site.css`. A page loads that file after the stylesheet of the UI bundle. The rules of the bundle that apply to a page of the frame are in cascade layers, so each rule of the frame wins with no `!important` and with no higher specificity. The frame does not use the class `theme-switcher`, because the bundle has rules for it outside a layer.

The bundle still mounts the search field and the theme switch. The frame gives their elements a place in the menu bar and sets their look with selectors that start at `.docs-site__search` and `.docs-site__theme`. Before the script runs, the page shows three plain theme keys, so the menu bar does not change its size when the script mounts the switch.

A link of the navigation keeps the class `md-nav__link`, because the link check of `devops_cli/docs/site.py` reads it.

A document with more than one `h1`, such as a resume, shows each `h1` after the first one as a section with a rule above it. The rule is a selector of the stylesheet (`h1 ~ h1`), so the renderer does not change the headings of a document.

## Rejected alternatives

- **Change the styles of the bundle (`web/src/styles.css`) and build it again.** Rejected: a build from the unchanged source gives other bytes than the file of git (#10939), so the pull request would also hold a dependency update. A stylesheet in the design package also keeps the look next to the tokens that it reads.
- **Put the rules of the frame into `phosphor.css`.** Rejected: `phosphor.css` holds components that each target uses, and other repositories export it. The page grid and the reading text of one renderer are not components.
- **Write the color values into the page as inline styles.** Rejected: the theme switch needs variables, and the design spec permits no literal color.
- **Keep the fonts of the system.** Rejected: docs/DESIGN.md, "Delivery", gives each web target the Google Fonts link, and the concept needs the three Source faces.
- **Hold the font files in the site.** Rejected for this change: the build of the font subsets is a separate task, and the report template already uses the link.
- **Draw the theme switch without the bundle.** Rejected: the bundle already keeps the choice of the reader in the storage of the browser and sets `data-theme`, which `tokens-dark-explicit.css` reads.
