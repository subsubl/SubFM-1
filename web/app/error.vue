<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="min-h-dvh flex flex-col">
    <SiteHeader />
    <main id="main" class="flex-1 pt-10 px-4">
      <div class="panel panel-accent max-w-xl mx-auto">
        <h1 class="text-2xl font-extrabold uppercase">{{ error?.statusCode === 404 ? 'Lost in the grid' : 'Signal lost' }}</h1>
        <p class="note mt-2">
          {{ error?.statusCode === 404
            ? 'That page drifted off the horizon. It may have been renamed, or the link is old.'
            : (error?.statusMessage || 'Something went wrong on this load.') }}
        </p>
        <div class="flex flex-wrap gap-3 mt-4">
          <NuxtLink to="/" class="btn">Back to the hub</NuxtLink>
          <NuxtLink to="/#apps" class="chip">All apps</NuxtLink>
          <NuxtLink to="/rescue/" class="chip">Rescue guide</NuxtLink>
        </div>
      </div>
    </main>
    <SiteFooter />
  </div>
</template>

<script setup lang="ts">
import type { NuxtError } from '#app'

const props = defineProps<{ error: NuxtError }>()

useSeoMeta({
  title: () => (props.error?.statusCode === 404 ? 'Page not found — SubFM-1' : 'Error — SubFM-1'),
})
</script>
