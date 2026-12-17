# UltraPlot Documentation (Astro)

UltraPlot's documentation is built with **Custom Astro 5**, **Pagefind** full-text search,
and a zero-Sphinx Python prebuild pipeline (`docs/scripts/`).

## Quick start

```bash
# From the repository root, install the optional axes used by the API reference
python -m pip install -e ".[docs]"
python docs/scripts/build_all.py

# Install JS dependencies and start the live dev server
cd docs
npm install
npm run dev
```

## Production build

```bash
# Regenerate API JSON, guides, gallery, rc table, plot types, aliases, and cheatsheets
python docs/scripts/build_all.py --execute --fetch-releases

# Build static HTML + Pagefind search index to docs/dist/
npm --prefix docs run build

# Verify internal links, anchors, static assets, reachability, and RST leaks
npm --prefix docs run check:links
# Also verify external HTTP/HTTPS URLs live
python docs/scripts/check_links.py --site-dir docs/dist --check-external
```

## Structure

- `notebooks/` — Executable Jupytext percent-format (`.py`) user guides (source of truth).
- `examples/` — Standalone reproducible gallery scripts grouped by topic.
- `scripts/` — Zero-Sphinx Python generators (`build_api.py`, `build_guides.py`, `build_gallery.py`, `build_extras.py`, `rst_to_md.py`).
- `src/content/docs/` — Native Markdown prose documentation pages.
- `src/pages/` — Custom Astro pages (Homepage, Guides, Plot Types, Gallery, Visual Alias Explorer, Cheatsheet, Configuration, API Reference, Why UltraPlot, What's New).
- `src/layouts/` & `src/components/` — Scientific-editorial layout, sidebar, scroll-spy TOC, Pagefind `⌘K` search, and figure lightbox.
- `public/images/` & `public/scripts/` — Static branding, example plots, alias map SVG, and lazy Draw.io viewer.
