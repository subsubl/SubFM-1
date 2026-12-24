<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="min-h-dvh flex flex-col">
    <a class="skip-link" href="#main">Skip to content</a>
    <SiteHeader />
    <main id="main" class="flex-1 pt-6">
      <slot />
    </main>
    <SiteFooter />
  </div>
</template>

<script setup lang="ts">
// ONE shell on EVERY route: header + footer + skip link identical everywhere;
// page content swaps inside <main> — no cross-route visual jumping (owner
// grievance: "No jumping"). Shared head meta handled by useSeoMeta per page.
useSeoMeta({
  ogSiteName: 'SubFM-1',
})
</script>
