<!-- SPDX-License-Identifier: GPL-3.0-only -->
# BUSY-CONTAINMENT — law #8 compliance wave record

Date: 2026-12-25 · Owner: Daedalus (LAB) · Branch: `feat/site-busy-containment`
Baseline: `main` @ `9472902` · Audit source of truth: `hyp1-study/BUSY-AUDIT.md`
(classes [A]–[D], fixes F1–F6, evidence in `site-audit-shots/busy-audit/`)

Owner law in force (masterplan Governance #8, verbatim gist):
**"No busy sign on live performance instruments is allowed."**

Setup flows (flasher / rescue / installer) are **EXEMPT-BY-DEFAULT** pending an
explicit owner ruling — their progress UIs were NOT touched this wave (table
carried forward at the bottom of this file).

---

## 1. The two reproduced offenders and their treatment

Both were reproduced LIVE inside the `/play/` iframe (vendored fm1-emu V0.6.1,
MIT © Joakim Eriksson, byte-intact from upstream CI commit `e8efd2af`;
provenance panel + `VENDORED.md` at `site/emu/`). The byte-intact law is
absolute: **no file under `site/emu/**` may ever be edited** (it would break
the provenance record). Containment therefore lives entirely in OUR shell
code (`web/app/pages/play.vue`), reaching into the SAME-ORIGIN frame document
after load — the house pattern already proven by `flasher.vue`'s `retint()`.

### Mechanism chosen

One host-injected stylesheet `<style id="subfm-busy-contain">` appended to the
frame document's `<head>` at iframe load (+ an idempotent 800 ms retry for the
cached-load race, same as `retint()`), plus ONE class toggle on `#status`
driven by a `MutationObserver`. Every rule is scoped to `[data-embed]`, so the
runtime's standalone page (`/emu/index.html` opened directly) keeps its
upstream look untouched. Zero vendored bytes changed — enforced three ways:
`git status` shows no `site/emu` diff, `pnpm assemble`'s fail-closed re-hash
gate passes (43 vendored bytes identical), and the deployed artifact's
`emu/main.js` sha256 prefix matches the `VENDORED.md` pin (`ea5aae231f77`).

### Per-offender treatment

| Offender | Audit ref | Treatment | Why |
|---|---|---|---|
| `#status` per-second telemetry line ("GLISER … · 100 MHz · 1.0x real time · load 97% · 91.7 s") | [B]1 — prime suspect for the owner's "busy signs when playing buttons" | **Suppressed while ticking.** A `MutationObserver` on `#status` toggles class `sf1-telemetry` whenever the text carries the telemetry signature (`'· load'` or `'real time'`); the injected CSS collapses it (`display:none`). Boot-phase strings ("click Start to boot", "starting audio…", "booting …") and plain errors never match the signature, so guidance stays visible and the line self-heals whenever the runtime rewrites it as a non-telemetry string. | Honest upstream diagnostics, but on OUR well a system-monitor readout ticking every second beside the instrument reads as busy chrome during performance. Suppression is phase-accurate: it hides exactly the ticking line, never the guidance. |
| `#perfwarn` amber alert box ("This device can't run GLISER … the sound breaks up" + Use 60 MHz / Copy a report / Report on GitHub / ✕) | [B]2 — reproduced MID-PERFORMANCE on slow devices | **Restyled + reanchored, NEVER silenced.** Injected CSS removes the amber alarm styling (neutral card ink `--line`/`--card`/`--dim`, smaller type, de-ambered primary button) and moves the box to the END of the deck column (`order: 99` — below the synth) instead of above the panel. All four controls stay visible and functional (the clock-lowering fix button is a REAL remedy; silencing would hide a genuine sound-breakup problem — the audit's own classification). | It is a real audio-quality diagnostic, not a fake busy sign — but visually it is exactly "a busy/warning sign while performing". Restyle-outside-the-alarm-position satisfies law #8's reading without lying about physics. Owner adjudication options (warn-inside vs outside vs silence-by-default-embed) remain open; this wave picks the middle, reversible-by-CSS option. |
| `.save-box` / `#save-status` "Saving…" | [B]4 | **Verified hidden — no action, no double-handling.** Live computed-style check under `[data-embed]`: `.save-box { display: none }` (upstream `style.css:310`), so "Saving…" can never appear on our surfaces. Our containment deliberately does NOT target it. | Audit instruction: verify, don't double-handle. Verified in a real browser against the assembled artifact. |
| AudioContext-resume stall (">45 s stuck on 'starting audio…' with Start disabled, no watchdog" under disabled/untrusted gesture) | [B]3 — one real defect, harness-artifact-adjacent | **Assessed; NO host-side softening this wave.** Carried upstream as drafted issue (a) (resume-watchdog + escape). Rationale: (1) the stall only occurs when `ac.resume()` never settles — a synthetic/untrusted-activation edge; real trusted clicks resolve promptly, and the audit itself classified boot strings as "transient, honest, mostly fine"; (2) any host-side fix would have to guess the frame's internal state machine from outside (polling a string, re-enabling a button we don't own), risking false-positive "escape" hints during slow-but-healthy boots — itself a new busy-ish chrome violation risk; (3) the principled fix (race `resume()` with a timeout, re-enable Start, honest status) belongs upstream where the promise lives. | Law #8 targets busy signs on LIVE PERFORMANCE surfaces; this edge is pre-performance boot. Deferring to the upstream issue keeps our shell honest and avoids duplicating upstream logic out-of-band. |

### Known residual (documented, accepted)

An error string that the vendored runtime PREPENDS to a telemetry line
(`"boot failed: … · load …"`) matches the signature and collapses with it.
Rare (mid-run boot failure), every failure path re-enables the Start button,
and the chassis status note keeps guiding the player. Accepted, documented
in code.

## 2. F1 / F2 status — DONE (optional-secondary items, this wave)

- **F1 (play.vue snapshot fast-path parity): IMPLEMENTED.** `onMounted` now
  resolves `?fw=` against the committed build-time snapshot SYNCHRONOUSLY
  before any fetch and mounts the iframe optimistically from the payload; the
  runtime catalog refreshes behind the scenes exactly like the shelf pages.
  Kills reliance on the measured 0.45 s "Loading the exhibit…" warm-reload
  window. Deliberate deviation from the siblings' `setup()`-time resolution,
  documented in code: `/play/` is prerendered WITHOUT the `?fw=` query, so a
  setup-time resolve would cause a hydration mismatch on every deep link; in
  `onMounted` the first paint matches the server exactly and the window
  closes one tick later. Refresh semantics: identical package NEVER remounts
  the frame; definitive withdrawal (opt-out / unknown id / no package URL)
  replaces the optimistic mount with the honest failure state; a transient
  blip never yanks a frame mid-session.
- **F2 (app/[id].vue not-found copy): IMPLEMENTED.** "…or the list is still
  loading" → "…or it isn't published" (the audit's proposed wording). With
  the snapshot fast-path, `entry == null` in production means genuinely
  unknown/renamed, not loading. The `:111` SSR comment was verified accurate
  and stays.
- **F3 (host-side containment): IMPLEMENTED** — section 1 above.
- **F4 (upstream issues): DRAFTED, NOT FILED.** Full draft text lives at
  `~/workspace/hyp1-study/upstream-fm1-emu-issue-DRAFT.md` (outside the repo,
  zero fence risk) and is embedded in the PR body for owner review. **The
  owner decides whether/when either issue is sent.**
- **F5 / F6 (apps/gliser/** "BUSY +1" relabel, HALT wording, README glow
  note): OUT OF SCOPE — firmware tree owned by another crew this hour and
  frozen pending freeze-lift.** Carried forward untouched.

## 3. Validation evidence (all executed, none fabricated)

Local gates (repo's own conventions: `web/README.md` commands, bare
`node --test` house rule, `pages.yml` deploy pipeline):

```
node --test tests/test_play.mjs tests/test_md.mjs   → 28/28 pass
  (incl. 2 NEW pins: isTelemetryReadout matched against the ACTUAL vendored
   main.js template markers read from site/emu/main.js at test time — the
   predicate cannot drift silently from the bundle)
pnpm install --frozen-lockfile                       → OK
pnpm generate                                        → 16 routes prerendered, build complete
pnpm assemble                                        → OK — 43 vendored bytes sha256-verified identical
```

Live DOM proofs (real browser against `pnpm preview`-served assembled
artifact, `http://localhost:8391/SubFM-1/play/?fw=gliser`; method mirrors the
audit's CDP approach):

- Containment sheet injected in-frame: `#subfm-busy-contain` present,
  `data-embed` set on the frame document, `#status` tracker attached.
- Telemetry collapse: writing the vendored template line verbatim
  (`GLISER Sound System · 100 MHz · 1.0x real time · load 97% · 91.7 s`)
  → computed `display: none`, class `sf1-telemetry`. Boot string
  (`booting GLISER…`) → `display: block`, class removed (self-heal proven).
- perfwarn restyle: revealed with the audit's exact text → computed border
  `rgb(58,59,63)` (neutral `--line`, NOT amber `#f2a33a`), background
  `rgb(30,31,34)` (`--card`), `order: 99`, geometry check
  `perfwarn.top (591) ≥ stage.bottom (579)` → reanchored BELOW the synth;
  buttons "Use 60 MHz" / "Copy a report" / "Report on GitHub ↗" / "✕" all
  present and styled neutral.
- save-box: `.save-box` computed `display: none` under `[data-embed]`
  (claim [B]4 verified; no double-handling).
- Screenshots banked (outside repo, like the audit's evidence):
  `~/workspace/site-audit-shots/busy-contain/before-offenders-visible-play-gliser.png`
  (containment stripped → BOTH offenders visible, vision-confirmed) and
  `…/after-contained-play-gliser.png` (containment live → NEITHER visible at
  panel top; perfwarn reanchored below the synth, vision-confirmed).
- Byte-integrity: source↔artifact sha256 equality for all 14 flat `site/emu`
  files + `VENDORED.md` pin prefixes (`index.html f708a8a35e39`,
  `main.js ea5aae231f77`) recomputed independently.

Post-deploy verification plan (overseer beat, after Pages redeploys):

1. `curl -s https://subsubl.github.io/SubFM-1/emu/main.js | sha256sum`
   → prefix must still be `ea5aae231f77` (bundle byte-intact in prod).
2. Open `https://subsubl.github.io/SubFM-1/play/?fw=gliser`, press Start,
   play; in DevTools console (frame context or via the parent):
   `document.querySelector('iframe').contentDocument.getElementById('subfm-busy-contain')`
   → the injected style element must exist.
3. During playback the `#status` telemetry line must never be visible;
   boot strings ("click Start to boot") must be visible before Start.
4. On a throttled/slow device (CPU throttle 4–6× in DevTools) the perfwarn
   must appear BELOW the synth in neutral gray styling, fully functional.
5. Warm reload with cache disabled: no multi-hundred-ms empty-well window
   (F1); the reserved well paints content on first hydration tick.

## 4. Setup-flow exemption table (carried forward from audit [D])

Awaiting explicit owner ruling; **exempt BY DEFAULT** per law scope (live
performance instruments). Nothing in this table was touched this wave.

| Surface | What it shows | Why exempt |
|---|---|---|
| `site/flasher/app.js` `state.busy` + `progress()` | "Reading the flash …%", "The unit is computing its own CRC", "Waiting for the helper to start — The unit is restarting", "Installing", "Sending m-bootloader" | Install/rescue flow: progress IS the product; the user initiated a deliberate write operation and expects staged feedback. Not a performance surface; law scope = live performance instruments. |
| `web/app/pages/flasher.vue`, `rescue.vue` | Guidance copy, deep-link hints, credit chips | Setup/documentation pages; no live-interaction busy states (grep-verified by the audit: no loading/busy strings beyond links/comments). NOTE: `flasher.vue`'s pre-existing `retint()` palette injection is unrelated chrome-retinting, untouched and untouched-by-design this wave (its progress UIs are exempt). |
| `useCatalog.ts` / `index.vue` "loading" COMMENTS | Code comments about runtime fetch | Not user-visible; internal honesty annotations. |
| Chassis `.well-led` green dot (`main.css`) | Static teal "ok" LED, aria-hidden | Decorative readiness dot, not a busy sign; never animates a wait state. |

If the owner rules the law extends to setup flows, the flasher progress UI
would need redesign — **not recommended**: it would hide real install
progress. Recorded for an explicit ruling either way.

Firmware-tree items ([C]: "BUSY +1" relabel, ACTIVITY hot-ink, HALT wording,
SAVE-glow README note) remain with the `apps/gliser/**` crew, post-freeze-lift,
per the audit's fix-list F5/F6.
