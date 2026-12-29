# Awesome Antigravity Plugins directory

The directory opens with a search box, the number of community and Marketplace entries, and the first page of results. The web panorama frames search between the observatory and rocket on desktop. On narrow screens the landscape sits below the search field. The README uses `assets/banner.svg`.

## Local preview

Run these commands from the repository root with Python 3.12. The build uses the standard library.

```sh
python3 scripts/validate.py
python3 scripts/build_site.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Open [English](http://127.0.0.1:8000/) or [简体中文](http://127.0.0.1:8000/zh/). Rebuild after editing the sources. GitHub Pages publishes `dist/` daily and on pushes to `main`.

Local builds use `scripts/repo_stats.json`. The full Pages build also uses authenticated `gh` for public repository data and Pillow for optimized images. Run the following from the root for that build.

```sh
python3 -m pip install 'Pillow>=10.3'
python3 scripts/refresh_stats.py --readmes dist/readmes --output dist/assets/current.json
python3 scripts/previews.py
python3 scripts/build_site.py --stats dist/assets/current.json --covers
```

The preview requests a rendered README when a visitor opens it. A failed or slow request falls back to a cached copy when available. The gallery filters out badges, logos and small images. Desktop, theme and quota plugins can also serve up to three local WebP previews from repository images.

## Private analytics

1. Set the Actions repository variable `GA_MEASUREMENT_ID` to the site's GA4 web stream ID (`G-…`) and rebuild Pages. Both languages share the stream. The tag runs on the canonical origin.
2. In GA4, register `plugin_slug` as an event-scoped custom dimension. Disable automatic history page views and automatic site search collection in Enhanced Measurement to avoid duplicate reports when filters change. The directory explicitly measures `view_search_results`, `search_empty`, `view_plugin`, `copy_install`, `visit_repository` and `bookmark_plugin`.
3. Enable the Analytics Data API for a project with read access to this dedicated property. Set `GA_PROPERTY_ID` (numeric ID) and `GA_ACCESS_TOKEN` (OAuth token with `analytics.readonly` scope) in your local environment. Run `python3 scripts/analytics.py` to refresh `private/analytics.html`. This local file is excluded from Git and the Pages artifact. A failed refresh preserves the previous report.

The report uses total users over the past 30 complete days for UV. The day-7 return rate combines first-visit cohorts from 8–14 days ago. A successful copy measures installation intent.

## Project map

| To change | Edit |
| --- | --- |
| Categories, subcategories, entries, order, trust labels and descriptions | `README.md` and `README_CN.md` in matching positions |
| Supported Markdown formats and plugin types | `scripts/catalog.py` |
| Entry checks, table of contents and language parity | `scripts/validate.py` |
| Category keys and icons, cards, featured entries, metadata and output paths | `scripts/build_site.py` |
| Historical heading links and numeric plugin IDs | `scripts/legacy_links.json` |
| Page layout, bilingual text and guides | `site/layout.html`, `site/index.html`, `site/plugin.html`, `site/collection.html` |
| Spacing, colors, responsive layouts | `site/directory.css`, `site/discover.css` |
| Search, filters, comparisons, bookmarks, gallery and dialogs | `site/directory.js`, `site/search.js`, `site/shared.js`, `site/page.js`, `site/readme.js` |
| First listing dates, weekly changes, maintenance, related items and collections | `scripts/discovery.py` |
| Web panorama, plugin illustrations, navigation icons and logo | `site/sky.webp`, `site/plugins.png`, `site/icons.svg`, `site/favicon.svg` |

Each plugin appears once, under its primary task. A `##` heading supplies the category name and a `###` heading supplies the subcategory. The site takes both labels from each README and derives the shared `group` key from the English subheading by collapsing repeated hyphens in its GitHub slug.

For a new category, add both section headings and their table links, map the English heading in `CATEGORIES`, and update the submission form in `.github/ISSUE_TEMPLATE/submit-plugin.yml`. Keep the category key stable so saved search URLs keep working. The order of `items` in `scripts/legacy_links.json` preserves old `#item-N` links. New entries get stable IDs from their repository URL or Marketplace ID.

## Interaction and layout

- The static HTML cycles through the categories one entry at a time so the first page covers every category. Selecting a category reveals its entries in README order. JavaScript adds 24-item pages, a grid or list view, and full descriptions in a dialog. On smaller screens the category sidebar becomes a menu.
- The template uses `{{English|简体中文}}` for paired labels and `$name` for values from the builder. Plugin data is escaped before insertion.
- Search matches all space-separated words across both languages. Smart search uses a local nearest-neighbour model trained on the catalog, weighted by term rarity and bilingual concepts. The `q`, `smart`, `category`, `group`, `source`, `type`, `tier`, `sort`, `page` and `view` parameters travel with the language link.
- Stars and Hot sort in descending order before pagination. Heat is `round(10 × log₂(1 + stars + 2 × forks) / (1 + days since push / 30))` at the snapshot date. Ties follow directory order and entries with missing metrics come last.
- Pages restores daily Star counts using Actions cache. Keep `dist/assets/star-history.json` between builds for up to 31 UTC days. Weekly gain requires snapshots exactly seven days apart. Growth divides net gain by the larger of 1 and the starting count. Sparklines use actual observations in the last 30 days. The New tab and weekly collection use first-parent Git history for README entries.
- The source filter selects community or Marketplace entries within any task. Category and subcategory counts reflect search, source, type and trust filters.
- Bookmarks use the repository URL or Marketplace ID and stay in the current browser. A link to the saved view opens the recipient's own bookmarks.
- `⌘K`, `Ctrl+K` and `/` focus search. `Esc` closes the active dialog. Each trust label opens the same permissions guide. Flagged entries carry a warning and omit the copy action.
- The palette uses a pale background `#f7f9fc`, navy text `#131f36` and blue accents `#2856d9`. Trust labels pair color with text. The `ART` patterns in the builder map English names, tags and descriptions to 16-pixel illustrations in `plugins.png`. The `--tile` values in the stylesheet index this strip from zero.

## Before publishing

Check the initial view, a multi-word search, combined type and trust filters, a language switch, the empty state, a bookmarked item, and a Marketplace ID on narrow and wide screens. The pull request workflow validates both Markdown catalogs and builds both pages. `SITE_URL` and `GOOGLE_SITE_VERIFICATION` configure the public URLs and verification metadata.
