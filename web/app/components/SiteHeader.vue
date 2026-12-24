<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <header class="site-header">
    <NuxtLink class="brand" to="/" aria-label="SubFM-1 home">
      <img :src="base + 'img/logo.svg'" width="28" height="28" alt="" />
      SubFM-1
    </NuxtLink>
    <!-- Public nav: musician-facing destinations ONLY (house voice-split law).
         No file names, no catalog.json, no schema links — plumbing lives in
         the footer's "For builders" zone. -->
    <nav class="site-nav" aria-label="Main">
      <NuxtLink to="/" :aria-current="isHome ? 'page' : undefined">Hub</NuxtLink>
      <NuxtLink to="/flasher/" :aria-current="isFlasher ? 'page' : undefined">Flasher</NuxtLink>
      <NuxtLink to="/play/" :aria-current="isPlay ? 'page' : undefined">Play</NuxtLink>
      <NuxtLink to="/rescue/" :aria-current="isRescue ? 'page' : undefined">Rescue</NuxtLink>
      <a href="https://github.com/subsubl/SubFM-1" rel="noopener" target="_blank">GitHub<span class="sr-only"> (opens in a new tab)</span></a>
    </nav>
  </header>
</template>

<script setup lang="ts">
const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'
const route = useRoute()
const flat = computed(() => route.path.replace(/\/index\.html$/, '').replace(/\/$/, ''))
const isHome = computed(() => flat.value === '' || flat.value === '/')
const isFlasher = computed(() => flat.value.startsWith('/flasher'))
const isPlay = computed(() => flat.value.startsWith('/play'))
const isRescue = computed(() => flat.value.startsWith('/rescue'))
</script>

<style scoped>
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
</style>
