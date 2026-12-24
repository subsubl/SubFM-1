<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="px-4 sm:px-0">
    <p class="crumb mb-2"><NuxtLink to="/#apps">← All apps</NuxtLink></p>

    <!-- TEMPLATE-DRIVEN SHELL: this ONE page renders for every catalog entry
         (pays off the automation-debt card — no hand-made per-app HTML any
         more). Content flows from the runtime catalog + gallery sync; nothing
         app-specific is hard-coded here. -->
    <div v-if="!entry" class="panel mt-4">
      <h1 class="text-2xl font-extrabold mb-2">App not found</h1>
      <p class="note">
        That app isn’t in the current shelf. It may have been renamed, or the list is still
        loading — <NuxtLink to="/#apps" class="text-mag hover:underline">back to all apps</NuxtLink>,
        or try reloading.
      </p>
    </div>

    <template v-else>
      <section class="hero mt-2" aria-labelledby="app-title">
        <div class="hero-grid-floor" aria-hidden="true"></div>
        <div class="hero-scanlines" aria-hidden="true"></div>
        <div class="hero-content">
          <p class="eyebrow"><span class="spark" aria-hidden="true">✦</span> {{ entry.author }}</p>
          <h1 id="app-title" class="display-title">{{ entry.name }} <span class="chip chip-version align-middle">v{{ entry.version }}</span></h1>
          <div class="flex flex-wrap gap-1.5 mb-3">
            <span :class="channelChipClass(entry)">{{ channelLabel(entry) }}</span>
            <span class="chip chip-license">{{ entry.license }}</span>
            <span v-for="t in entry.tags" :key="t" class="chip">{{ t }}</span>
          </div>
          <p class="max-w-[46rem] text-[1.05rem]">{{ entry.description }}</p>
          <ul v-if="highlights.length" class="mt-2 space-y-1 text-[0.95rem] text-lav-dim list-none p-0">
            <li v-for="h in highlights" :key="h">✦ {{ h }}</li>
          </ul>
        </div>
      </section>

      <!-- hero art: real device-screen render -->
      <div v-if="screens.length" class="gallery-main mt-4">
        <img
          :src="base + screens[0]"
          :alt="`${entry.name} running on the FM-1 device screen`"
          width="850" height="480"
          loading="eager" decoding="async"
          class="w-full h-auto"
        />
      </div>
      <div v-else class="shot-fallback mt-4" aria-hidden="true">
        <span class="note">device art arrives with the next release</span>
      </div>

      <!-- CTAs wired: install-via-flasher (preselected), play-in-browser, notes -->
      <section class="panel mt-4 flex flex-wrap gap-3 items-center" aria-label="Get this app">
        <a class="btn" :href="flasherDeepLink(entry)">Install via flasher</a>
        <a v-if="playable" class="btn-play" :href="playDeepLink(entry)">▶ Play in browser</a>
        <a v-if="notesUrl" :href="notesUrl" rel="noopener" target="_blank" class="chip">Release notes ↗</a>
        <a :href="entry.source" rel="noopener" target="_blank" class="chip ml-auto">Source on GitHub ↗</a>
      </section>

      <!-- full gallery: carousel + lightbox, lazy-loaded -->
      <ScreenGallery v-if="screens.length > 1" :screens="screens" :app-name="entry.name" />

      <!-- facts -->
      <section class="panel mt-4" aria-labelledby="facts-h">
        <h2 id="facts-h" class="text-lg font-extrabold mb-2">The details</h2>
        <dl class="facts">
          <dt>Version</dt><dd>{{ entry.version }}</dd>
          <dt>Channel</dt><dd>{{ channelLabel(entry) }}{{ entry.channel ? ` (release metadata: ${entry.channel})` : '' }}</dd>
          <dt>Licence</dt><dd>{{ entry.license }}</dd>
          <dt>Device identity</dt><dd><code>{{ entry.identity }}</code></dd>
          <dt>Needs SubCore</dt><dd><code>{{ entry.min_subcore }}</code></dd>
          <dt>Boards</dt><dd>{{ (entry.boards ?? ['fm1']).join(', ') }}</dd>
          <dt>Package size</dt><dd>{{ sizeLabel }}</dd>
          <dt v-if="entry.artifact?.sha256">SHA-256</dt>
          <dd v-if="entry.artifact?.sha256" class="mono-wrap">
            {{ entry.artifact.sha256 }}
            <button type="button" class="chip ml-1" @click="copyHash">copy</button>
            <span v-if="copied" class="note note-ok ml-1" role="status">copied ✓</span>
          </dd>
        </dl>
        <p class="note mt-2 mb-0">
          The hash above comes from the release’s own build output — never hand-written. The flasher
          re-verifies it against your download before anything is offered to the unit.
        </p>
        <p v-if="entry.notes" class="note mt-2 mb-0">{{ entry.notes }}</p>
      </section>

      <!-- honest channel explainer derived mechanically -->
      <section class="panel mt-4" aria-labelledby="channel-h">
        <h2 id="channel-h" class="text-lg font-extrabold mb-1">What “{{ channelLabel(entry) }}” means</h2>
        <p class="note m-0">{{ channelExplanation }}</p>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { CatalogEntry } from '~/composables/useCatalog'

const route = useRoute()
const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'

const entry = shallowRef<CatalogEntry | null>(null)
const gallery = useState<Record<string, { screens: string[]; highlights: string[] }>>('gallery-data', () => ({} as Record<string, { screens: string[]; highlights: string[] }>))

const appId = computed(() => String(route.params.id ?? ''))

// SSR/prerender source: resolve from the committed snapshot synchronously so
// the generated HTML carries real app content (gallery + hero + CTAs), not a
// loading stub. Runtime refresh happens in onMounted below.
{
  Object.assign(gallery.value, snapshotGallery())
  const snap = snapshotCatalog()
  entry.value = snap?.firmwares.find((f) => f.id === appId.value) ?? null
}
const screens = computed(() => gallery.value[appId.value]?.screens ?? [])
const highlights = computed(() => gallery.value[appId.value]?.highlights ?? [])
const playable = computed(() => entry.value?.emulator_fallback !== false && Boolean(pickPackageUrl(entry.value!)))
const notesUrl = computed(() => (entry.value ? releaseNotesUrl(entry.value) : null))
const sizeLabel = computed(() => {
  const b = entry.value?.artifact?.size_bytes
  if (!b) return '—'
  return b > 1024 * 1024 ? `${(b / (1024 * 1024)).toFixed(2)} MiB` : `${Math.round(b / 1024)} KiB`
})
const channelExplanation = computed(() => {
  switch (entry.value?.channel) {
    case 'beta':
      return 'Beta — tested on host renders in CI, but NOT yet bench-verified on real hardware. Perfectly usable for playing around; keep your backup handy.'
    case 'dev':
      return 'Development channel — not installation-grade. Peek, don’t flash.'
    default:
      return 'Full release — see the release notes on GitHub for what was tested and how.'
  }
})

useSeoMeta({
  title: () => (entry.value ? `${entry.value.name} v${entry.value.version} — SubFM-1` : 'App — SubFM-1'),
  description: () => (entry.value ? entry.value.description.slice(0, 150) : 'App details — SubFM-1 community firmware hub for the M-VAVE FM-1.'),
})

const copied = ref(false)
async function copyHash() {
  if (!entry.value?.artifact?.sha256) return
  try {
    await navigator.clipboard.writeText(entry.value.artifact.sha256)
    copied.value = true
    setTimeout(() => { copied.value = false }, 2000)
  } catch {
    /* clipboard unavailable (insecure context) — the hash is visible anyway */
  }
}

onMounted(async () => {
  const [cat, g] = await Promise.all([loadCatalog(), loadGallery()])
  if (g) Object.assign(gallery.value, g)
  entry.value = cat?.firmwares.find((f) => f.id === appId.value) ?? null
})

async function loadGallery(): Promise<Record<string, { screens: string[]; highlights: string[] }> | null> {
  try {
    const res = await fetch(`${base}data/gallery.json`, { cache: 'no-cache' })
    if (!res.ok) return null
    return await res.json()
  } catch {
    return null
  }
}
</script>
