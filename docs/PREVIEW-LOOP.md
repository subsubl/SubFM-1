# Preview loop — named screens → PR evidence → site gallery

How visual work in this repo goes from engine code to something a reviewer can
see without hardware, and (candidate path) to the hub site. Written as the
WP-B B3 deliverable of the design-language tooling quad; the rendering side
lives in `fm-1-subcore` (host rig, golden screens), the evidence/packaging side
lives here.

The loop has four stations. Nothing in it requires hardware; every render is
produced by the same C engine that ships on the device (the host build compiles
`firmware/src/*.c` natively), so what you see is what the panel shows — modulo
the 565 quantisation documented below.

```
 named screens (engine)                PR evidence                     site (candidate)
┌───────────────────────┐   PNGs   ┌────────────────────────┐  hot-link? ┌──────────────┐
│ app_main() scene flow │ ───────► │ build/host/<id>/       │ ─────────► │ app page      │
│ + scripts/*.txt hosts │  strips  │  <stem>-screen-*.png   │  or mirror │  gallery slot │
└───────────────────────┘  GIFs    └────────────────────────┘            └──────────────┘
        host rig                    stitched by hand/script               pages.yml UNTOUCHED
```

## 1. Render named screens (no hardware)

`build_app.py --host-tests` compiles the overlaid engine natively and runs
SubCore's `tests/run_host.sh`; every screen the engine visits lands as a PNG:

    python3 tools/build_app.py myapp --host-tests
    # -> build/myapp.fwsc (+ .sha256, + build/myapp/firmware.json)
    # -> build/host/myapp/myapp-screen-<ms>.png   (one per rendered screen)
    # -> build/host/myapp/myapp.wav               (audio proof, same run)

Conventions that make renders *named* rather than anonymous:

- **One screen per engine state change.** The host script (`apps/<id>/scripts/*.txt`)
  drives knob/encoder events; each distinct UI page should be reachable and
  should settle before the next event fires, so the PNG timestamps map 1:1 onto
  screens. Name them in the PR text ("screen-0ms = main, screen-400ms = menu").
- **Golden hashes double as regression baselines.** Compute FNV-1a (or SHA-256)
  over each PNG and keep the table in the app README or a `goldens.txt`; a CI
  step re-renders and diffs. One render, two consumers: regression gate today,
  site screenshot source tomorrow. (The `fm-1-subcore` kit harness produces the
  canonical golden tables for house screens.)
- **Renders are device-truth at 565.** The host framebuffer is RGB565 by
  construction (same pixel format as the ST7789 panel), so a render cannot
  flatter colours the panel cannot show. Do not "enhance" previews.

## 2. Stitch strips and GIFs for PRs

Reviewers read PRs on phones; a wall of 240×240 PNGs is unreadable. Stitch:

- **Contact strips**: concatenate screens horizontally (or vertically for
  page-flip sequences) with 1 px separators, upscaled 2× nearest-neighbour so
  pixels stay crisp:

      python3 - <<'EOF'
      from PIL import Image
      import glob
      paths = sorted(glob.glob("build/host/myapp/myapp-screen-*.png"))
      imgs = [Image.open(p).resize((Image.open(p).width * 2,
                                    Image.open(p).height * 2),
                                   Image.NEAREST) for p in paths]
      strip = Image.new("RGB", (sum(i.width for i in imgs) + len(imgs) - 1,
                                max(i.height for i in imgs)), (10, 9, 24))
      x = 0
      for i in imgs:
          strip.paste(i, (x, 0)); x += i.width + 1
      strip.save("build/host/myapp/strip.png")
      EOF

- **Motion GIFs** for animated changes (rolling digits, wipes): capture the
  frames the host rig already emits, then

      python3 - <<'EOF'
      from PIL import Image
      import glob
      frames = [Image.open(p).convert("P", palette=Image.ADAPTIVE, colors=64)
                for p in sorted(glob.glob("build/host/myapp/myapp-screen-*.png"))]
      frames[0].save("build/host/myapp/motion.gif", save_all=True,
                     append_images=frames[1:], duration=120, loop=0)
      EOF

  Keep GIFs ≤ ~20 frames / ≤ 2 MB: PR review surfaces choke on heavier media,
  and the JIANT precedent (262 KB of pre-baked screens overflowing the app
  region) is a warning about asset culture, not just flash budgets.

- **Attach to the PR**, never just link: GitHub renders attached images inline;
  links to `build/` artifacts rot the moment the runner dies. The upload step
  in `.github/workflows/app-release.yml` already archives host renders as
  workflow artifacts for the record.

## 3. Site-gallery ingestion — hot-link vs mirror (DECISION RECORDED)

Candidate path for hub app pages (`site/app/<id>/`), **not wired in this PR** —
`pages.yml` is deliberately untouched (rule: workflows stay out of scope unless
trivially additive; this is not).

| Option | What | Pros | Cons |
| --- | --- | --- | --- |
| **Hot-link** | App pages `<img>` the release-asset URLs (`.../releases/download/<tag>/<screen>.png`) that `emit_firmware_json()` already emits for tag builds | zero repo weight; single source of truth; auto-updates on re-release | browsers often block GitHub release-asset fetches cross-origin (the exact reason `site/fw/` mirrors packages); link rot if a release is deleted; no CSP-friendly domain |
| **Mirror** | Copy chosen renders into `site/img/apps/<id>/` at release time (same pattern as the `site/fw/` package mirror) | same-origin, cacheable, CSP-clean, survives release deletion | repo/site weight grows; needs a copy step somewhere (deploy-time or a tiny tool) |

**Decision (recorded, pending owner sign-off at merge review): mirror-first for
anything user-facing; hot-link only for transient PR evidence.** Rationale: the
repo already made this call for firmware packages — `site/catalog.json` lists
the Pages mirror FIRST because "browsers are often blocked from fetching GitHub
release assets cross-origin" (docs/CATALOG.md). Screenshots on public app pages
deserve the same treatment. Mirror copies must carry the release tag + sha256
of the source render in a sidecar or filename so provenance survives (AC-18:
never present an image without knowing which build produced it).

Ingestion mechanics when this is wired (future PR, owned by the site workstream):

1. Source: the release's flat `*-screen-*.png` assets (same files
   `firmware.json`'s absolute `screenshot` URL points at — one canonical pick
   per app, chosen by the app author, not scraped).
2. Destination: `site/img/apps/<id>/<tag>-<name>.png`, mirrored at deploy time
   exactly like `site/fw/`.
3. Catalog: the optional `screenshots[]` field already exists in
   `docs/catalog.schema.json` (https-only enforced by the validator); populating
   it from releases is an **emitter-alignment item for `tools/make_catalog.py`**
   — flagged here, NOT edited in this PR (house rule; see the PR body note).
4. Honesty rule: gallery images are host-rig renders of the shipping engine.
   Label them as such on the page ("rendered by the firmware's own host build"),
   never as product photography.

## 4. What this loop does NOT do

- No device capture pipeline exists or is claimed (no camera, no panel photos);
  every image in this repo is a render, and says so.
- No automated gallery publishing: `pages.yml` unchanged; the mirror step above
  is a proposal awaiting owner decision + a future PR.
- No animation beyond GIF strips: the studio-grade motion exporter (JIANT
  `landing_anim`-style draw-op clips) remains an open ecosystem gap
  (study §3.2 gap #3) — out of scope for WP-B.

## Asset licence classes (enforced at conversion)

Every image crossing into SubFM-1 must declare its licence provenance at
conversion time; `tools/img2subcore.py` **refuses** anything undeclared or
unacceptable (exit 3, `LICENSE REFUSAL` — a distinct failure mode from size
violations, which stay exit 0 here and exit 6 at the build gate). Accepted
classes, exactly:

| Class | Meaning | Ecosystem precedent / why it is safe |
| --- | --- | --- |
| `CC0` | Public-domain dedication; no rights reserved by the source | SLOOP's own sampled kit (`assets/samples-cc0/KIT`) — the clean fix for the asset debt |
| `ORIGINAL` | Our own work (house-palette-derived art authored in this repo) | Site-derived hexes are ours; ratified design-language palette |
| `OFL` | SIL Open Font License 1.1 | Terminus font already shipped under OFL in the base lineage |
| `MIT-BSD-Apache-with-text` | Permissive MIT/BSD/Apache-2.0 material whose copyright notice + full licence text travel with the asset | m-flasher (MIT) vendoring pattern in LICENSING.md |

The declaration is stamped into the emitted C snippet's `SUBCORE-ASSET`
provenance marker (`license=<CLASS>`) and **surfaced per asset** in both the
converter's size report and the build gate's budget breakdown, so the ledger
is auditable straight from build logs. The gate fails closed (exit 7 — again
distinct from exit 6) on any *declared* class outside the table; undeclared
markers from pre-amendment or hand-authored tables are surfaced with an
advisory rather than retro-failing existing apps (additive rule).

**Why (attribution ledger).** The Learn-from-13 study's systemic-debt finding:
every Felucca-lineage repo inherited Hügelton's *"all rights reserved, licence
terms will be published later"* asset carve-out (`icons.png`, `panel.jpg`,
sample pack — Felucca `LICENSING.md:5-8`), and nearly every downstream fork
has been carrying that unresolved debt for 12+ weeks without anyone resolving
it. The repos that stayed clean did so by sourcing CC0 kits or original art
with provenance. Baking the CC0-or-original rule into the pipeline means
SubFM-1 assets **never join that debt**: no pixel enters the tree without a
declared, acceptable class, recorded where a reviewer can see it.

## Fixtures note

The stitch/GIF snippets above operate on real host-render output during
development. Test fixtures for the tooling itself live under
`tests/fixtures/` and are obviously synthetic (see `tests/fixtures/README.md`);
nothing under `tests/` is ever presented as a real render.