<script setup lang="ts">
import { useData } from 'vitepress'
import { onMounted, ref, useId, watch } from 'vue'

const props = defineProps<{ code: string }>()
const { isDark } = useData()
const id = `mermaid-${useId()}`
const source = decodeURIComponent(props.code)
const svg = ref('')

async function draw() {
  const { default: mermaid } = await import('mermaid')
  mermaid.initialize({ startOnLoad: false, theme: isDark.value ? 'dark' : 'neutral' })
  svg.value = (await mermaid.render(id, source)).svg
}

onMounted(draw)
watch(isDark, draw)
</script>

<template>
  <div v-if="svg" class="mermaid-diagram" v-html="svg" />
  <pre v-else class="mermaid-diagram">{{ source }}</pre>
</template>
