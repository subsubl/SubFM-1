<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="px-4 sm:px-0">
    <p class="crumb mb-2"><NuxtLink to="/#apps">← Back to the hub</NuxtLink></p>

    <h1 class="text-3xl font-extrabold uppercase tracking-tight">
      Flash your <span class="text-mag">FM-1</span> from the browser
    </h1>
    <p class="note max-w-[46rem] mt-1">
      Connect your unit with a USB cable, press <strong class="text-lav">Connect</strong>, and the
      flasher walks you through backup and install over USB MIDI. Nothing leaves your device.
      Deep links like <code>?fw=subtest</code> preselect an app for you.
    </p>
    <p class="note note-warn max-w-[46rem] mt-1">
      Back up first, always — <NuxtLink to="/rescue/" class="text-mag hover:underline">the rescue guide</NuxtLink> takes two minutes.
    </p>

    <!-- Credit chip (tasteful, per licensing wave): core attribution OUTSIDE
         the frame; the vendored page keeps its own attribution footer inside. -->
    <p class="mt-3 flex flex-wrap gap-2">
      <span class="chip">flasher core: M-Flasher web edition · MIT © Julius Vitkauskas</span>
      <a href="flasher-core/VENDORED.md" class="chip" :aria-label="`Provenance and licence record for the vendored flasher (${vendoredHref})`">provenance &amp; licence ↗</a>
    </p>

    <noscript>{{ NO_JSCRIPT }}</noscript>

    <!-- Vendor chrome ABSORBED (byte-intact law): the vendored m-flasher page
         is mounted UNMODIFIED at /flasher-core/ inside our exhibit well. Its
         runtime resolves ../catalog.json and ./assets/ relative to ITS OWN
         location, so the alias mount keeps every vendored relative path
         working without editing a single byte. Our shell owns header/footer/
         titles around it; a runtime-injected variable-override stylesheet
         retints the interior to the house palette (CSS custom properties only
         — zero file edits). -->
    <VendorFrame
      ref="frame"
      :src="embedSrc"
      title="Web flasher for the M-VAVE FM-1 (M-Flasher web edition)"
      :height="720"
      @load="retint"
    />

    <section class="panel mt-4" aria-labelledby="limits-h">
      <h2 id="limits-h" class="text-lg font-extrabold mb-1">What the web flasher can’t do</h2>
      <p class="note m-0">
        The embedded flasher is the M-Flasher web edition (MIT), vendored here byte-for-byte at a
        pinned commit. Its upstream README documents the limits — we quote them rather than letting
        anyone rediscover them the hard way: it can’t write the boot or key areas from a backup,
        can’t help a stock unit that won’t start (that needs M-Flasher on a computer or a USB_KEY
        dongle), and needs m-bootloader 2.2+ for the full MIDI-mode backup route. Full quoted
        limits live in the <NuxtLink to="/rescue/" class="text-mag hover:underline">rescue guide</NuxtLink>.
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
useSeoMeta({
  title: 'Web flasher — SubFM-1',
  description: 'Back up, restore and install community firmware on an M-VAVE FM-1 over USB MIDI, straight from the browser. Hash-verified packages, nothing leaves your device.',
})

const config = useRuntimeConfig()
const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '') + '/'
const route = useRoute()
const vendoredHref = `${base}flasher-core/VENDORED.md`

// plain-text no-JS honesty message (element children inside <noscript> would
// permanently mismatch at hydration — see the NOTE in pages/index.vue)
const NO_JSCRIPT = 'This page needs JavaScript: the flasher talks to your unit over Web MIDI, which only runs with scripts on. With JavaScript off, use the desktop tools described in the Rescue page.'

// ?fw=<id> deep-link semantics SURVIVE: pass the query through to the vendored
// page's OWN location (its app.js reads location.search for the preselect).
const embedSrc = computed(() => {
  const qs = route.query.fw ? `?fw=${encodeURIComponent(String(route.query.fw))}` : ''
  return `${base}flasher-core/index.html${qs}`
})

const frame = ref<InstanceType<typeof VendorFrame> | null>(null)

// External override stylesheet layered OVER the vendored CSS at runtime:
// remap their :root palette variables to the house tokens. Pure CSS-variable
// injection into the same-origin iframe document — no vendored byte touched.
const OVERRIDE = `:root{--bg:#0a0918;--panel:#161331;--line:#322c55;--text:#edeafc;--dim:#b6b0d4;--accent:#ff6ec7;--warn:#fb923c;--bad:#ffa1b4;color-scheme:dark}`
function retint() {
  try {
    const doc = frame.value?.frameEl?.contentDocument
    if (!doc?.head) return
    if (doc.getElementById('subfm-retint')) return
    const style = doc.createElement('style')
    style.id = 'subfm-retint'
    style.textContent = OVERRIDE
    doc.head.appendChild(style)
  } catch {
    // cross-origin safety net: interior keeps upstream colors, shell still ours
  }
}

onMounted(() => {
  // in case the frame cached and fired load before hydration wired the handler
  setTimeout(retint, 800)
})
</script>
