<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <article class="card" :aria-labelledby="`card-h-${entry.id}`">
    <!-- real device-screen render from the curated gallery (home cards carry
         actual imagery — owner grievance c); graceful fallback art when an
         entry has no screens yet -->
    <NuxtLink :to="`/app/${entry.id}/`" class="block" tabindex="-1" aria-hidden="true">
      <img
        v-if="heroScreen"
        :src="base + heroScreen"
        :alt="`${entry.name} running on the FM-1 device screen`"
        class="w-full h-auto rounded-md border border-line bg-ink-deep"
        width="850"
        height="480"
        loading="lazy"
        decoding="async"
      />
      <div v-else class="shot-fallback" aria-hidden="true">
        <span class="note">art coming with the next release</span>
      </div>
    </NuxtLink>

    <div class="flex items-baseline gap-2 flex-wrap">
      <h3 :id="`card-h-${entry.id}`" class="m-0 text-[1.1rem] font-extrabold">
        <NuxtLink :to="`/app/${entry.id}/`" class="text-lav no-underline hover:text-cyanx">{{ entry.name }}</NuxtLink>
      </h3>
      <span class="chip chip-version">v{{ entry.version }}</span>
      <!-- honest channel badge, derived MECHANICALLY from release metadata -->
      <span :class="channelChipClass(entry)">{{ channelLabel(entry) }}</span>
      <span class="chip chip-license">{{ entry.license }}</span>
    </div>

    <p class="m-0 text-[0.93rem]">{{ entry.description }}</p>

    <p v-if="highlights.length" class="m-0 text-[0.85rem] text-lav-dim">
      {{ highlights.slice(0, 3).join(' · ') }}
    </p>

    <div class="flex flex-wrap gap-1.5">
      <span v-for="t in entry.tags" :key="t" class="chip">{{ t }}</span>
    </div>

    <div class="mt-auto flex flex-wrap gap-2 items-center pt-1">
      <!-- CTAs wired: install-via-flasher (preselected), play-in-browser, notes -->
      <a class="btn text-[0.85rem]" :href="flasherDeepLink(entry)">Install via flasher</a>
      <a
        v-if="playable"
        class="btn-play text-[0.85rem]"
        :href="playDeepLink(entry)"
      >▶ Play in browser</a>
      <a
        v-if="releaseNotesUrl(entry)"
        :href="releaseNotesUrl(entry)!"
        rel="noopener" target="_blank"
        class="chip ml-auto"
      >Release notes ↗</a>
    </div>
  </article>
</template>

<script setup lang="ts">
import type { CatalogEntry } from '~/composables/useCatalog'

const props = defineProps<{ entry: CatalogEntry }>()
const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'

const gallery = useState<Record<string, { screens: string[]; highlights: string[] }>>('gallery-data', () => ({} as Record<string, { screens: string[]; highlights: string[] }>))

const heroScreen = computed(() => gallery.value[props.entry.id]?.screens?.[0] ?? null)
const highlights = computed(() => gallery.value[props.entry.id]?.highlights ?? [])
const playable = computed(() => props.entry.emulator_fallback !== false && Boolean(pickPackageUrl(props.entry)))
</script>
