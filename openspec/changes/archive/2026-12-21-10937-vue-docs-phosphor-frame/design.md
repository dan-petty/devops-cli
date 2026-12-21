# Design: #10937

The frame is markup and one stylesheet. `_render_page_html` writes the markup with the classes of `phosphor.css` and with classes that start with `docs-site`. `docs_site_css()` joins the token layers, `phosphor.css` and `css/docs-site.css`, and the build writes the text to `assets/design/site.css`. A page loads that file after the stylesheet of the UI bundle. The rules of the bundle that apply to a page of the frame are in cascade layers, so each rule of the frame wins with no `!important` and with no higher specificity. The frame does not use the class `theme-switcher`, because the bundle has rules for it outside a layer.

The bundle still mounts the search field and the theme switch. The frame gives their elements a place in the menu bar and sets their look with selectors that start at `.docs-site__search` and `.docs-site__theme`. Before the script runs, the page shows three plain theme keys, and the place of the search field has the height of the field (its line, its padding and its border). Thus the menu bar does not change its size when the script mounts the switch and the field, at each width.

A link of the navigation keeps the class `md-nav__link`, because the link check of `devops_cli/docs/site.py` reads it.

The menu bar stays at the top from `breakpoint.md`, and it has two rows at the narrow end of that range (88 px at 640 px). The root element has a `scroll-padding-top` of `space.16` plus `space.8` (96 px) from that width, so a jump to a heading and a move of the keyboard focus stop under the bar. The concept has `space.16`, because its menu bar has one row.

Each box that scrolls to the side has `tabindex="0"`, `role="region"` and a name, as the scroll boxes of the Project review page have. A Markdown table has no caption, so the name is the kind of the box and its number on the page (`Table 1`, `Code block 2`). For a code block the box that scrolls is its `<code>`, because the long line must move between the feed strips of the panel.

A site with one page has no search field. It has no navigation too, unless the navigation holds an external link (the Project review), which has no other place on the page. The main part has the id `docs-site.main`: the id of a heading holds no period, so a heading `Main` cannot take the id of the skip link target.

An `h2` is a section with the spacing of docs/DESIGN.md, "Spacing and layout": `space.16` above it, a 1 px rule and `space.6` padding. The rule is above the heading, as the section rule of the phosphor layer and of the concept is; `report.css` has it under the heading. A document with more than one `h1`, such as a resume, shows each `h1` after the first one as such a section. The rule is a selector of the stylesheet (`h1 ~ h1`), so the renderer does not change the headings of a document.

## Rejected alternatives

- **Change the styles of the bundle (`web/src/styles.css`) and build it again.** Rejected: a build from the unchanged source gives other bytes than the file of git (#10939), so the pull request would also hold a dependency update. A stylesheet in the design package also keeps the look next to the tokens that it reads.
- **Put the rules of the frame into `phosphor.css`.** Rejected: `phosphor.css` holds components that each target uses, and other repositories export it. The page grid and the reading text of one renderer are not components.
- **Write the color values into the page as inline styles.** Rejected: the theme switch needs variables, and the design spec permits no literal color.
- **Keep the fonts of the system.** Rejected: docs/DESIGN.md, "Delivery", gives each web target the Google Fonts link, and the concept needs the three Source faces.
- **Hold the font files in the site.** Rejected for this change: the build of the font subsets is a separate task, and the report template already uses the link.
- **Draw the theme switch without the bundle.** Rejected: the bundle already keeps the choice of the reader in the storage of the browser and sets `data-theme`, which `tokens-dark-explicit.css` reads.
