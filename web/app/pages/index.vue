<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="px-4 sm:px-0">
    <!-- HERO: contained grid floor + scanlines (decor lives INSIDE the clipped
         box — it can never overlap copy at any width; owner grievance d fixed
         structurally, not by patching positions) -->
    <section class="hero mt-2" aria-labelledby="hero-title">
      <div class="hero-grid-floor" aria-hidden="true"></div>
      <div class="hero-scanlines" aria-hidden="true"></div>
      <svg class="hero-motif" viewBox="0 0 120 68" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id="motif-ramp" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="#ff6ec7" />
            <stop offset="0.55" stop-color="#fb923c" />
            <stop offset="1" stop-color="#67e8f9" />
          </linearGradient>
        </defs>
        <circle cx="46" cy="34" r="26" fill="none" stroke="url(#motif-ramp)" stroke-width="3.5" />
        <circle cx="74" cy="34" r="26" fill="none" stroke="url(#motif-ramp)" stroke-width="3.5" opacity="0.65" />
      </svg>
      <div class="hero-content">
        <p class="eyebrow"><span class="spark" aria-hidden="true">✦</span> two operators · one horizon <span class="spark" aria-hidden="true">✦</span></p>
        <h1 id="hero-title" class="display-title">Community firmware hub + open web flasher for the M-VAVE&nbsp;FM-1</h1>
        <p class="max-w-[46rem]">
          Every app here builds on the same
          <a href="https://github.com/subsubl/fm-1-subcore" rel="noopener" class="text-mag hover:underline">SubCore</a>
          base and ships as a hash-verified package you can install straight from your browser over USB&nbsp;MIDI —
          nothing leaves your device. Back up your unit first; the
          <NuxtLink to="/rescue/" class="text-mag hover:underline">rescue guide</NuxtLink> takes two minutes.
        </p>
        <p class="note max-w-[46rem]">
          Apps appear below automatically when a release is published. New here?
          <NuxtLink to="/play/" class="text-mag hover:underline">Play an app in your browser first</NuxtLink> — no cable needed.
        </p>
      </div>
    </section>

    <!-- FLASH & BACKUP -->
    <section class="panel panel-accent mt-6" aria-labelledby="flash-title">
      <h2 id="flash-title" class="text-xl font-extrabold mb-2 text-balance"><span aria-hidden="true">⚡</span> Flash &amp; backup</h2>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 mb-2.5">
        <NuxtLink to="/flasher/" class="btn">Open the web flasher</NuxtLink>
        <p class="m-0">
          Back up your unit first, always —
          <NuxtLink to="/rescue/" class="text-mag hover:underline">read the rescue guide</NuxtLink> before your first flash.
        </p>
      </div>
      <p id="midi-note" class="note m-0" role="status">{{ midiNote }}</p>
      <!-- NOTE: text-only interpolation on purpose. With scripting enabled the
           HTML parser treats <noscript> children as RAW TEXT, so element
           children here would permanently mismatch at hydration (console.error);
           plain text serializes identically on both sides. Navigation for
           no-JS visitors goes through the always-visible nav above. -->
      <noscript>{{ NO_JSCRIPT_MIDI }}</noscript>
    </section>

    <!-- APPS -->
    <section id="apps" class="mt-8" aria-labelledby="apps-title">
      <h2 id="apps-title" class="text-xl font-extrabold mb-1 text-balance"><span aria-hidden="true">🎛️</span> Apps for your FM-1</h2>
      <p class="note mb-3" role="status">{{ statusNote }}</p>

      <div v-if="tags.length > 1" class="flex flex-wrap gap-1.5 mb-4" role="group" aria-label="Filter apps by tag">
        <button
          type="button"
          class="chip chip-filter"
          :aria-pressed="activeTag === null"
          @click="activeTag = null"
        >all</button>
        <button
          v-for="t in tags"
          :key="t"
          type="button"
          class="chip chip-filter"
          :aria-pressed="activeTag === t"
          @click="activeTag = t"
        >{{ t }}</button>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-5 mt-3">
        <AppCard v-for="entry in visibleEntries" :key="entry.id" :entry="entry" />
      </div>

      <div v-if="loadFailed" class="panel mt-3">
        <p class="note note-warn m-0">
          The app shelf couldn’t load right now. Your connection may be offline, or the list is
          being refreshed — try reloading. Meanwhile, every app’s source and releases live on
          <a href="https://github.com/subsubl/SubFM-1" rel="noopener" class="text-mag hover:underline">GitHub</a>.
        </p>
      </div>
      <noscript>{{ NO_JSCRIPT_SHELF }}</noscript>
    </section>
  </div>
</template>

<script setup lang="ts">
import type { CatalogEntry } from '~/composables/useCatalog'

useSeoMeta({
  title: 'SubFM-1 — community firmware hub for the M-VAVE FM-1',
  description: 'Community firmware hub + open web flasher for the M-VAVE FM-1: app cards with real device-screen renders, hash-verified installs over USB MIDI, browser player, backup & rescue guidance.',
  ogTitle: 'SubFM-1 — community firmware hub for the M-VAVE FM-1',
  ogDescription: 'App cards, web flasher over USB MIDI, browser player and rescue guidance for the M-VAVE FM-1 pocket synth.',
})

const catalog = shallowRef<CatalogEntry[] | null>(null)
const loadFailed = ref(false)
const activeTag = ref<string | null>(null)

// no-JS honesty messages (plain text — see the noscript NOTE above)
const NO_JSCRIPT_MIDI = 'JavaScript is off, so browser support cannot be checked here. The web flasher needs a Chromium-based desktop browser (Chrome, Edge, Brave, Opera class) on Windows, macOS or Linux, served over HTTPS. Without Web MIDI, use the desktop tools described in the Rescue page.'
const NO_JSCRIPT_SHELF = 'The app shelf needs JavaScript here. With it off, browse the release page on GitHub — every published app is listed there with its download.'

const gallery = useState<Record<string, { screens: string[]; highlights: string[] }>>('gallery-data', () => ({} as Record<string, { screens: string[]; highlights: string[] }>))

// SSR/prerender source: the committed snapshot (validated). The runtime fetch
// below then refreshes it — musicians never see either mechanism.
{
  const snap = snapshotCatalog()
  if (snap) catalog.value = snap.firmwares
  Object.assign(gallery.value, snapshotGallery())
}

const statusNote = computed(() => {
  if (!catalog.value) return loadFailed.value ? '' : 'Loading the app shelf…'
  if (!catalog.value.length) return 'No apps are published yet — the shelf fills itself when the first release lands.'
  return `${catalog.value.length} app${catalog.value.length === 1 ? '' : 's'} published · each one installs over USB MIDI with a verified package.`
})

const tags = computed(() => {
  const set = new Set<string>()
  for (const e of catalog.value ?? []) for (const t of e.tags ?? []) set.add(t)
  return [...set].sort()
})

const visibleEntries = computed(() => {
  const list = catalog.value ?? []
  if (!activeTag.value) return list
  return list.filter((e) => (e.tags ?? []).includes(activeTag.value!))
})

// ---- runtime catalog fetch (behind the scenes; never surfaced as mechanism) ----
onMounted(async () => {
  const [cat, g] = await Promise.all([loadCatalog(), loadGallery()])
  if (cat) {
    catalog.value = cat.firmwares
    Object.assign(gallery.value, g)
  } else if (!catalog.value) {
    loadFailed.value = true
  }
})

async function loadGallery(): Promise<Record<string, { screens: string[]; highlights: string[] }>> {
  try {
    const config = useRuntimeConfig()
    const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '')
    const res = await fetch(`${base}/data/gallery.json`, { cache: 'no-cache' })
    if (!res.ok) return {}
    return await res.json()
  } catch {
    return {}
  }
}

// ---- Web MIDI feature detection (carried from the old hub, same honest note) ----
const midiNote = ref('Checking this browser for USB MIDI support…')
onMounted(() => {
  const hasMidi = typeof navigator !== 'undefined' && 'requestMIDIAccess' in navigator
  if (!hasMidi) {
    midiNote.value = 'This browser has no USB MIDI support — the web flasher needs Chrome, Edge, Brave or Opera on a computer. Everything else here works anywhere.'
  } else if (!window.isSecureContext) {
    midiNote.value = 'USB MIDI needs a secure connection (HTTPS). You’re on one now — the flasher is ready.'
  } else {
    midiNote.value = 'This browser supports USB MIDI: the flasher can reach your FM-1 directly over a USB cable.'
  }
})
</script>
