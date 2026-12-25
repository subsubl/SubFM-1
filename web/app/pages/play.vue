<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="px-4 sm:px-0">
    <p class="crumb mb-2"><NuxtLink to="/#apps">← Back to the hub</NuxtLink></p>

    <h1 class="text-3xl font-extrabold uppercase tracking-tight">
      Play <span class="text-mag">{{ resolved?.ok ? resolved.entry.name : 'in the browser' }}</span>
    </h1>
    <p class="note mt-1 max-w-[46rem]" role="status">{{ statusNote }}</p>

    <!-- exhibit chassis: reserved geometry from first paint (CLS discipline),
         vendored runtime mounts same-origin inside OUR well -->
    <div v-if="resolved?.ok" class="well mt-4">
      <span class="well-led" aria-hidden="true"></span>
      <iframe
        ref="frameEl"
        class="well-frame"
        :src="embedSrc"
        :title="`${resolved.entry.name} running in the SubFM-1 browser player`"
        :style="{ height: frameHeight + 'px' }"
        referrerpolicy="no-referrer"
        @load="onFrameLoad"
      ></iframe>
    </div>
    <div v-else class="panel mt-4" role="status">
      <p class="m-0 note">{{ statusNote }}</p>
      <p v-if="resolved && !resolved.ok" class="note mt-2 mb-0">
        Browse the <NuxtLink to="/#apps" class="text-mag hover:underline">app shelf</NuxtLink> and press
        “Play in browser” on anything that offers it.
      </p>
    </div>

    <noscript>{{ NO_JSCRIPT }}</noscript>

    <!-- honest feature gate (evaluated BEFORE any multi-MB wasm is fetched) -->
    <section v-if="gate && !gate.ok" class="panel mt-4" aria-labelledby="gate-h">
      <h2 id="gate-h" class="text-lg font-extrabold mb-1">This browser can’t run the player</h2>
      <ul class="note m-0 list-disc pl-5">
        <li v-for="r in gate.reasons" :key="r">{{ r }}</li>
      </ul>
    </section>

    <!-- Core credits as tasteful chips + full credit ledger -->
    <p class="mt-4 flex flex-wrap gap-2">
      <span class="chip">emulator core: fm1-emu v0.6.1 · MIT © Joakim Eriksson</span>
      <a :href="`${base}emu/VENDORED.md`" class="chip">provenance &amp; licence ↗</a>
    </p>

    <section class="panel mt-4" aria-labelledby="credits-h">
      <h2 id="credits-h" class="text-lg font-extrabold mb-2">What you are playing, and who made it</h2>
      <dl class="facts">
        <dt>Runtime</dt>
        <dd>
          <a href="https://github.com/joakimeriksson/fm1-emu" rel="noopener" class="text-mag hover:underline">fm1-emu</a>
          by Joakim Eriksson (MIT) — the M-VAVE FM-1 emulated at chip level in WebAssembly: its
          pi32v2 CPU, screen and audio, running firmwares unchanged. Vendored byte-for-byte from
          upstream’s CI build of commit <code>e8efd2af</code>; provenance and the zero-modification
          record in <a :href="`${base}emu/VENDORED.md`" class="text-mag hover:underline">VENDORED.md</a>.
        </dd>
        <dt>This page</dt>
        <dd>SubFM-1 chassis, catalog resolution and credits — our look, our code.</dd>
        <dt>Package</dt>
        <dd>The app’s actual release image, fetched same-origin from our SHA-256-verified mirror — never a guessed or third-party copy.</dd>
        <dt>Saves</dt>
        <dd>Patch/bank edits persist in <em>this browser’s</em> IndexedDB under this site’s origin, keyed by package hash. Nothing is uploaded; clearing site data clears them.</dd>
        <dt>Playing</dt>
        <dd>Press <strong class="text-lav">Start</strong> inside the player to boot, then play from the computer keyboard (<kbd>A</kbd>…<kbd>'</kbd> = C4–F5, <kbd>Z</kbd>/<kbd>X</kbd> octave, <kbd>Space</kbd> PLAY) or connect a MIDI keyboard. Full key map inside the player.</dd>
      </dl>
      <p class="note mt-2 mb-0">
        Not made or endorsed by M-VAVE; “FM-1” belongs to its owner. The emulator runs the firmware
        exactly as shipped — any quirks you hear are the firmware’s, not ours.
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import type { CatalogEntry } from '~/composables/useCatalog'
import { snapshotCatalog } from '~/composables/useCatalog'
import { buildEmbedSrc, isTelemetryReadout, playerFeatures, resolvePlayTarget } from '~/composables/usePlayer'

useSeoMeta({
  title: 'Play in the browser — SubFM-1',
  description: 'SubFM-1 self-hosted browser player: the app’s actual firmware image running under chip-level emulation (vendored fm1-emu runtime, MIT © Joakim Eriksson) — same-origin from our verified mirror.',
})

const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'
const route = useRoute()

const resolved = shallowRef<ReturnType<typeof resolvePlayTarget> | null>(null)
const gate = shallowRef<ReturnType<typeof playerFeatures> | null>(null)
const embedSrc = ref('')
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameHeight = ref(640)

// plain-text no-JS honesty message (element children inside <noscript> would
// permanently mismatch at hydration — see the NOTE in pages/index.vue)
const NO_JSCRIPT = 'This page needs JavaScript: it resolves the app’s package and mounts the emulator runtime into the exhibit above. With JavaScript off nothing can boot — the credits further down still hold, and the hub lists every app.'

// ---------------------------------------------------------------------------
// Busy-chrome containment — owner law #8: "No busy sign on live performance
// instruments is allowed." The vendored fm1-emu bundle stays BYTE-INTACT
// (site/emu/VENDORED.md: never edit files inside site/emu/); the iframe is
// SAME-ORIGIN, so OUR shell reaches into its document after load and contains
// the two chrome pieces the busy audit reproduced MID-PERFORMANCE
// (hyp1-study/BUSY-AUDIT.md [B]1-2, evidence in site-audit-shots/busy-audit/):
//
//  1. #status per-second telemetry ("GLISER … · 100 MHz · 1.0x real time ·
//     load 97% · 91.7 s", written once per second by the vendored main.js) —
//     a system-monitor readout ticking beside the instrument. Once its text
//     carries the telemetry signature it is collapsed (display:none) via a
//     single class toggle; boot-phase strings ("click Start to boot",
//     "starting audio…", "booting …") never match the signature and stay
//     visible, so guidance is never swallowed and the line self-heals back
//     whenever the runtime rewrites it as a non-telemetry string.
//  2. #perfwarn — a REAL audio-quality diagnostic ("the sound breaks up"),
//     never silenced: restyled from amber alarm to a quiet neutral footnote
//     (card ink, no amber fill) and reanchored to the END of the deck column
//     (grid order, below the synth) so a slow device reads as a calm notice,
//     not a busy sign above the well. All four controls (lower clock / copy a
//     report / report link / dismiss) stay visible and functional.
//
// Mechanism = one host-injected <style> + one class toggle on #status, the
// same same-origin injection pattern the flasher chassis already uses
// (pages/flasher.vue retint()). Every rule is scoped to [data-embed], so the
// runtime's standalone page keeps its upstream look untouched. Known residual
// (documented, accepted): an error string that the runtime PREPENDS to a
// telemetry line ("boot failed: … · load …") matches the signature and is
// collapsed with it — rare (mid-run boot failure), the Start button re-enables
// on every failure path, and the chassis note keeps guiding the player.
// ---------------------------------------------------------------------------
const BUSY_CONTAIN_STYLE_ID = 'subfm-busy-contain'
const BUSY_CONTAIN_CSS = `
/* host-injected busy-chrome containment (owner law #8) — zero vendored bytes
   edited; see the long comment in pages/play.vue. Scoped to [data-embed]: the
   runtime's standalone page keeps its upstream chrome untouched. */
[data-embed] #status.sf1-telemetry { display: none; }
[data-embed] #perfwarn {
  order: 99;
  border: 1px solid var(--line);
  background: var(--card);
  color: var(--dim);
  font-size: 12.5px;
  padding: 7px 10px;
  border-radius: 8px;
}
[data-embed] #perfwarn p { flex: 1 1 100%; }
[data-embed] #perfwarn .acts { font-size: 12.5px; }
[data-embed] #perfwarn button.primary {
  background: var(--well);
  border-color: var(--line);
  color: var(--ink);
  font-weight: 400;
}
`

/** Idempotent containment pass over the same-origin frame document. Safe to
 *  call on every frame load AND on the cached-load retry (both markers guard
 *  against double-injection / double-observation). The telemetry predicate
 *  itself lives in web/shared/player-core.mjs (pure, node --test covered). */
function containBusyChrome(doc: Document) {
  try {
    if (doc.head && !doc.getElementById(BUSY_CONTAIN_STYLE_ID)) {
      const style = doc.createElement('style')
      style.id = BUSY_CONTAIN_STYLE_ID
      style.textContent = BUSY_CONTAIN_CSS
      doc.head.appendChild(style)
    }
    const status = doc.getElementById('status')
    if (!status || status.hasAttribute('data-sf1-contained')) return
    status.setAttribute('data-sf1-contained', '')
    const sync = () => {
      status.classList.toggle('sf1-telemetry', isTelemetryReadout(status.textContent ?? ''))
    }
    sync()
    // the vendored main.js rewrites #status once per second (textContent);
    // observe text so the collapse tracks the telemetry phase exactly
    new MutationObserver(sync).observe(status, { childList: true, characterData: true, subtree: true })
  } catch {
    // cross-origin safety net (cannot happen on our same-origin mount): the
    // frame keeps its upstream chrome; the shell around it is unaffected
  }
}

const statusNote = computed(() => {
  const r = resolved.value
  if (!r) return 'Loading the exhibit…'
  if (r.ok) return `${r.entry.name} v${r.entry.version} — press Start inside the player to boot it.`
  switch (r.kind) {
    case 'missing-fw': return 'Pick an app to play: open the hub and press “Play in browser” on any card that offers it.'
    case 'opt-out': return 'This app’s author opted out of browser play (its entry says so). Install it to your unit with the web flasher instead.'
    case 'unknown-id': return 'No app with that name is in the current shelf — it may have been renamed. The hub lists everything available.'
    case 'no-package-url': return 'That app’s entry carries no playable package URL right now — check its release notes on GitHub.'
    default: return 'The catalog couldn’t be read on this load — try reloading, or browse the hub.'
  }
})

onMounted(async () => {
  // honest feature gate FIRST — before any multi-MB wasm fetch
  gate.value = playerFeatures()
  const fw = typeof route.query.fw === 'string' ? route.query.fw : null

  // FAST PATH (busy-audit F1, parity with index.vue / app/[id].vue): resolve
  // from the committed build-time snapshot SYNCHRONOUSLY, before any fetch,
  // so the iframe mounts from the payload in the same tick as hydration —
  // instead of waiting on catalog.json + the JSON-schema + the dynamically
  // imported ajv chunk (the audit measured a 0.45 s "Loading the exhibit…"
  // window on a warm, cache-disabled reload; on slow networks it stretched to
  // seconds while the reserved well sat empty). Deliberately in onMounted
  // rather than setup(): /play/ is prerendered WITHOUT the ?fw= query, so a
  // setup-time resolve would make the client's first paint structurally
  // differ from the served HTML on every deep link (hydration mismatch).
  // Here the first paint matches the server exactly and the window closes
  // one tick later; the served string survives only as the honest
  // pre-hydration fallback, per the audit's own framing.
  const snap = snapshotCatalog()
  if (snap) {
    const early = resolvePlayTarget(snap, fw)
    resolved.value = early
    if (early.ok) {
      // the vendored runtime page, mounted SAME-ORIGIN under the project path
      embedSrc.value = buildEmbedSrc(`${base}emu/index.html`, early.pkg, early.entry.name)
    }
  }

  // behind-the-scenes refresh (exactly like the shelf pages): the runtime
  // catalog wins when it disagrees with the snapshot. An identical package
  // NEVER remounts the frame; a newer one remounts at most once, within the
  // first second of page life — long before any performance can be underway.
  const cat = await loadCatalog()
  const fresh = resolvePlayTarget(cat, fw)
  const cur = resolved.value
  const withdrawn = !fresh.ok && ['opt-out', 'unknown-id', 'no-package-url'].includes(fresh.kind)
  if (withdrawn) {
    // the refreshed catalog DEFINITIVELY withdraws playability (author opted
    // out, the id is gone, the entry carries no package): the honest failure
    // state replaces any optimistic snapshot mount. TRANSIENT unreadability
    // never yanks a frame — loadCatalog() already fell back to the committed
    // snapshot internally on network blips, so a here-'invalid-catalog' means
    // the snapshot itself is bad and nothing was mounted from it anyway.
    resolved.value = fresh
    embedSrc.value = ''
  } else if (fresh.ok && (!cur || !cur.ok || cur.pkg !== fresh.pkg)) {
    // runtime catalog offers a playable target the snapshot lacked (or a
    // newer package for the same id): swap at most once, pre-performance
    resolved.value = fresh
    const src = buildEmbedSrc(`${base}emu/index.html`, fresh.pkg, fresh.entry.name)
    if (src !== embedSrc.value) embedSrc.value = src
  } else if (!cur) {
    // no usable snapshot and nothing withdrawn: the runtime outcome stands,
    // honest failure kinds included
    resolved.value = fresh
  }
  // else: the snapshot mount stands untouched — identical package, or a
  // disagreement too transient to act on mid-session.
})

onMounted(() => {
  // cached-load safety net (same pattern as flasher.vue retint()): the frame
  // may have fired load before hydration wired the handler — containment is
  // idempotent, so retrying is always safe
  setTimeout(() => {
    const doc = frameEl.value?.contentDocument
    if (doc) containBusyChrome(doc)
  }, 800)
})

function onFrameLoad() {
  nextTick(() => {
    const doc = frameEl.value?.contentDocument
    // law #8 containment FIRST: inject the override sheet + start tracking
    // #status before the vendored runtime's first per-second rewrite lands
    if (doc) containBusyChrome(doc)
    try {
      if (doc?.documentElement) {
        const h = Math.max(doc.documentElement.scrollHeight, doc.body?.scrollHeight ?? 0)
        if (h > 200) frameHeight.value = Math.min(h + 24, 4000)
      }
    } catch { /* keep reserved height */ }
  })
}
</script>
