<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <footer class="site-footer">
    <!-- For builders: ALL plumbing demoted here (voice-split law — engineering
         references live away from musician surfaces). -->
    <section class="mb-4" aria-labelledby="builders-h">
      <h2 id="builders-h" class="text-[0.72rem] font-bold uppercase tracking-[0.14em] text-lav-dim mb-1">For builders</h2>
      <ul class="flex flex-wrap gap-x-4 gap-y-1 list-none p-0 m-0 text-[0.82rem]">
        <li><a :href="base + 'catalog.json'" class="text-mag hover:underline">firmware catalog (JSON)</a></li>
        <li>
          <a href="https://github.com/subsubl/SubFM-1/blob/main/docs/catalog.schema.json" rel="noopener" target="_blank" class="text-mag hover:underline">catalog schema</a>
        </li>
        <li>
          <a href="https://github.com/subsubl/SubFM-1/blob/main/docs/CATALOG.md" rel="noopener" target="_blank" class="text-mag hover:underline">consumption guide</a>
        </li>
        <li>
          <a href="https://github.com/subsubl/SubFM-1/tree/main/apps" rel="noopener" target="_blank" class="text-mag hover:underline">app source folders</a>
        </li>
        <li>
          <a href="https://github.com/subsubl/SubFM-1/blob/main/docs/ADDING-AN-APP.md" rel="noopener" target="_blank" class="text-mag hover:underline">add an app</a>
        </li>
      </ul>
      <p class="note mt-1 text-[0.78rem]">
        The catalog is regenerated on every release, validated, and published CC BY 4.0;
        packages are mirrored same-site at deploy time because browsers are often blocked
        from fetching GitHub release assets cross-origin.
      </p>
    </section>

    <p class="mb-3">
      <strong class="text-lav">Lineage:</strong>
      <a href="https://github.com/hugelton/Felucca" rel="noopener">Felucca</a> (Leo Kuroshita / Hügelton Instruments) →
      <a href="https://github.com/isod89/sloop-fm1" rel="noopener">SLOOP</a> (isod89) →
      OberVave &amp; <a href="https://github.com/wav0902/wav-fm1" rel="noopener">Dinghy</a> (zvenson / wav0902) →
      <a href="https://github.com/subsubl/fm-1-subcore" rel="noopener">SubCore</a> →
      SubFM-1 (SubSpace ported from <a href="https://github.com/charlesvestal/fm1-amb" rel="noopener">AMB-1</a> by Charles Vestal, SUBTEST, GLISER, TWOOP).
      SMK-37 board layer: M.&nbsp;Geisler (genkigenki). Loader-screen idea: Skiff / illuminus5.
      Terminus font: SIL OFL&nbsp;1.1. JieLi AC79 SDK: Apache-2.0, build-time only.
    </p>
    <p class="mb-3">
      <strong class="text-lav">Licences:</strong> own code GPL-3.0-only · catalog data CC&nbsp;BY&nbsp;4.0 ·
      browser player core: <a href="https://github.com/joakimeriksson/fm1-emu" rel="noopener">fm1-emu</a>
      (MIT © 2026 Joakim Eriksson) · flasher core: M-Flasher web edition
      (MIT © Julius Vitkauskas), modified by SubFM-1. Full attribution, the vendored-component
      register and the credits ledger:
      <a href="https://github.com/subsubl/SubFM-1/blob/main/LICENSING.md" rel="noopener">LICENSING.md</a> ·
      <a href="https://github.com/subsubl/SubFM-1/blob/main/docs/CREDITS.md" rel="noopener">CREDITS.md</a>.
    </p>
    <p class="mb-3 note">
      SubFM-1 is a community project, <strong class="text-lav">not made or endorsed by M-VAVE</strong>.
      “M-VAVE”, “FM-1”, “SMK-37” and “MKE-P37” belong to their owners.
      Installing firmware is at your own risk — <NuxtLink to="/rescue/">back up first</NuxtLink>.
    </p>
    <p class="text-lav-dim">© 2026 SubFM-1 · GPL-3.0-only</p>
  </footer>
</template>

<script setup lang="ts">
const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'
</script>
