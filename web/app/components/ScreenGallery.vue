<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <!-- In-design gallery: carousel + lightbox, lazy-loaded images from the
       curated apps/<app>/docs/screens pool (synced at build time). -->
  <div v-if="screens.length" class="mt-4">
    <h2 class="text-xl font-extrabold mb-2" id="gallery-h">On the device screen</h2>
    <div class="gallery-main" role="group" aria-labelledby="gallery-h">
      <img
        :src="base + screens[active]"
        :alt="altFor(screens[active])"
        :width="imgW"
        :height="imgH"
        loading="lazy"
        decoding="async"
      />
      <div class="absolute inset-x-0 bottom-0 flex items-center justify-between px-2 py-1 bg-ink-deep/70">
        <button type="button" class="gallery-nav" aria-label="Previous screen" @click="prev">‹</button>
        <span class="note text-[0.75rem]">{{ active + 1 }} / {{ screens.length }}</span>
        <button type="button" class="gallery-nav" aria-label="Next screen" @click="next">›</button>
      </div>
    </div>
    <!-- thumbnail rail -->
    <div class="flex gap-2 mt-2 overflow-x-auto pb-1" role="tablist" aria-label="Screen thumbnails">
      <button
        v-for="(s, i) in screens"
        :key="s"
        type="button"
        class="gallery-thumb shrink-0"
        :aria-current="i === active ? 'true' : undefined"
        :aria-label="`Show screen ${i + 1}`"
        @click="active = i"
      >
        <img :src="base + s" alt="" width="96" height="54" loading="lazy" decoding="async" class="block h-[54px] w-auto rounded" />
      </button>
    </div>
    <!-- lightbox -->
    <dialog
      ref="lightboxEl"
      class="p-0 border border-line rounded-hub bg-ink-deep text-lav max-w-[92vw]"
      aria-label="Enlarged screen view"
      @click.self="closeLightbox"
    >
      <img :src="base + screens[active]" :alt="altFor(screens[active])" class="block max-w-[90vw] max-h-[85vh] w-auto h-auto" />
      <div class="flex justify-end p-2">
        <button type="button" class="chip" @click="closeLightbox">Close ✕</button>
      </div>
    </dialog>
    <button type="button" class="btn mt-2 text-[0.8rem]" @click="openLightbox">⛶ Enlarge</button>
  </div>
</template>

<script setup lang="ts">
const props = defineProps<{ screens: string[]; appName: string }>()
const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'
// device screens are 850x480 renders (host-test assets); reserve the box to
// avoid CLS while lazy images settle
const imgW = 850
const imgH = 480

const active = ref(0)
const lightboxEl = ref<HTMLDialogElement | null>(null)

function altFor(screen: string): string {
  const name = screen.split('/').pop()?.replace(/\.png$/i, '').replace(/[-_]/g, ' ') ?? 'screen'
  return `${props.appName} on the FM-1 device screen: ${name}`
}
function prev() { active.value = (active.value - 1 + props.screens.length) % props.screens.length }
function next() { active.value = (active.value + 1) % props.screens.length }
function openLightbox() { lightboxEl.value?.showModal() }
function closeLightbox() { lightboxEl.value?.close() }

onMounted(() => {
  // keyboard carousel when the gallery group has focus
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
function onKey(e: KeyboardEvent) {
  const main = document.querySelector('.gallery-main')
  if (!main || !main.contains(document.activeElement) && document.activeElement !== document.body) return
  if (e.key === 'ArrowLeft') prev()
  if (e.key === 'ArrowRight') next()
}
</script>
