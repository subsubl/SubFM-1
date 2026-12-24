<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="well mt-4">
    <span class="well-led" aria-hidden="true"></span>
    <!-- Vendor chrome isolation: the embedded runtime keeps ITS OWN styling
         inside the frame (fidelity beats theme); OUR shell owns everything
         around it. Same-origin mount; reserved geometry from first paint so
         loading shifts nothing (CLS discipline). -->
    <iframe
      ref="frameEl"
      class="well-frame"
      :src="src"
      :title="title"
      :style="{ height: heightPx + 'px' }"
      loading="lazy"
      referrerpolicy="no-referrer"
      @load="onLoad"
    ></iframe>
  </div>
</template>

<script setup lang="ts">
const props = withDefaults(defineProps<{
  src: string
  title: string
  /** reserved well height in px (responsive via CSS clamp on the wrapper too) */
  height?: number
}>(), { height: 640 })

const emit = defineEmits<{ (e: 'load'): void }>()
const frameEl = ref<HTMLIFrameElement | null>(null)
const heightPx = ref(props.height)

function onLoad() {
  // let the vendored page settle, then adopt its natural content height so
  // the well never shows dead space or scrolls twice (measured, not guessed)
  nextTick(() => {
    try {
      const doc = frameEl.value?.contentDocument
      if (doc?.documentElement) {
        const h = Math.max(doc.documentElement.scrollHeight, doc.body?.scrollHeight ?? 0)
        if (h > 200) heightPx.value = Math.min(h + 24, 4000)
      }
    } catch {
      // cross-origin safety net: keep the reserved height
    }
    emit('load')
  })
}

watch(() => props.src, () => { heightPx.value = props.height })

defineExpose({ frameEl })
</script>
