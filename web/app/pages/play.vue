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
import { buildEmbedSrc, playerFeatures, resolvePlayTarget } from '~/composables/usePlayer'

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
  const cat = await loadCatalog()
  const fw = typeof route.query.fw === 'string' ? route.query.fw : null
  resolved.value = resolvePlayTarget(cat, fw)
  if (resolved.value.ok) {
    // the vendored runtime page, mounted SAME-ORIGIN under the project path
    embedSrc.value = buildEmbedSrc(`${base}emu/index.html`, resolved.value.pkg, resolved.value.entry.name)
  }
})

function onFrameLoad() {
  nextTick(() => {
    try {
      const doc = frameEl.value?.contentDocument
      if (doc?.documentElement) {
        const h = Math.max(doc.documentElement.scrollHeight, doc.body?.scrollHeight ?? 0)
        if (h > 200) frameHeight.value = Math.min(h + 24, 4000)
      }
    } catch { /* keep reserved height */ }
  })
}
</script>
