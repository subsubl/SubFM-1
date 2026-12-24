# SubFM-1 hub — `web/` (Nuxt 4 + Vue 3 + Tailwind static export)

One design system for every route of https://subsubl.github.io/SubFM-1/ :
home, template-driven app shells, flasher, browser player, rescue. The synthwave
identity (deep-indigo base, magenta→sun→cyan ramp, chrome bevels, contained
grid-horizon decor) is carried over from the retired hand-made site and codified
in `tailwind.config.ts` + `app/assets/css/main.css`.

## Commands (node 22 pinned via repo-root `.node-version`, pnpm via corepack)

```sh
cd web
pnpm install            # frozen in CI (--frozen-lockfile; lockfile committed)
pnpm sync               # derive gallery assets from apps/<id>/docs/screens + READMEs
pnpm generate           # nuxt generate -> .output/public (pregenerate runs sync)
pnpm assemble           # merge export + byte-intact vendored mounts -> dist-site/
pnpm preview            # serve dist-site/ under the /SubFM-1/ project path (:8377)
```

Local end-to-end walk (mirrors production layout):

```sh
pnpm generate && pnpm assemble && pnpm preview
# then open http://localhost:8377/SubFM-1/ ...
```

## How it fits the pipeline (contracts preserved)

- `site/catalog.json` stays the catalog's home (written by `tools/make_catalog.py`,
  validated by `tools/validate_catalog.py`, committed by the Catalog bot). It is
  served at the STABLE URL `/SubFM-1/catalog.json` and fetched at RUNTIME behind
  the scenes — validated against the real `docs/catalog.schema.json` (ajv,
  dynamically imported) with a structural-checker fallback and a committed
  build-time snapshot for prerender/SSR. No plumbing appears in public nav;
  builder links live in the footer's "For builders" zone.
- `pnpm assemble` copies `site/emu/**` → `dist-site/emu/` and `site/flasher/**`
  → `dist-site/flasher-core/` BYTE-INTACT and re-hashes every copied file against
  its source, failing closed on mismatch (the byte-intact law, enforced at build
  time). The alias mount keeps the vendored pages' relative fetches working
  (`lib/catalog.js` → `../../catalog.json` resolves to the stable URL from both
  depths) without editing a single vendored byte.
- App routes are DERIVED from the catalog (`nuxt.config.ts` reads
  `site/catalog.json` for the prerender list): one template shell per entry —
  no hand-made per-app HTML exists any more. New releases appear automatically
  when the Catalog bot commits and Pages redeploys.
- Vendor chrome is absorbed, not edited: our shell owns header/footer/titles;
  the vendored m-flasher page is isolated in an iframe inside an exhibit well,
  retinted at runtime by injecting CSS custom-property overrides into the
  same-origin frame document (zero file edits). Credits travel as chips plus the
  verbatim attribution rows in the footer; VENDORED.md files ride along in the
  artifact.
- `.nojekyll` is written into the artifact (the Nuxt export ships `_nuxt/`
  underscore dirs). `site/fw/` (deploy-time mirror) is picked up by assemble when
  present; the workflow's mirror step is unchanged.

## Structure

```
web/
  nuxt.config.ts        baseURL /SubFM-1/ · prerender routes derived from catalog
  tailwind.config.ts    the ONE design system (palette tokens = old site.css :root)
  app/
    assets/css/main.css design-system component layer (panels, chips, buttons,
                       hero decor CONTAINED, wells, gallery, facts)
    components/         SiteHeader · SiteFooter (For-builders zone) · AppCard ·
                        ScreenGallery (carousel+lightbox) · VendorFrame (iframe well)
    composables/        useCatalog (runtime fetch + schema validation) ·
                        usePlayer (re-export surface for shared/player-core.mjs)
    layouts/default.vue the shell on EVERY route (skip link, header, main, footer)
    pages/              index · app/[id] · flasher · play · rescue · error
  shared/
    player-core.mjs     framework-free pure glue (tested under bare node --test
                        by tests/test_play.mjs) — no Vue/DOM imports allowed here
    md-core.mjs         sanitising markdown renderer (moved from site/js/md.js;
                        tested by tests/test_md.mjs)
  scripts/
    sync-app-assets.mjs pregenerate: screens/highlights/logo/schema derivation
    assemble-site.mjs   artifact assembly + vendored byte re-hash gate
    serve-merged.mjs    local preview server rooted at the /SubFM-1/ prefix
  public/img/logo.svg   brand mark (moved from site/img/, tracked)
```
