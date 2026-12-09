<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ text: string }>()

type Inline = { kind: 'text' | 'strong' | 'emphasis' | 'code' | 'link'; text: string; href?: string }
type Block = { kind: 'paragraph' | 'heading' | 'quote' | 'code'; text: string }
  | { kind: 'ordered' | 'unordered'; items: string[] }

function inline(text: string): Inline[] {
  const parts: Inline[] = []
  const tokens = /\x60([^\x60\n]+)\x60|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|(?<!!)\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g
  let start = 0
  for (const match of text.matchAll(tokens)) {
    const index = match.index ?? 0
    if (index > start) parts.push({ kind: 'text', text: text.slice(start, index) })
    if (match[1]) parts.push({ kind: 'code', text: match[1] })
    else if (match[2]) parts.push({ kind: 'strong', text: match[2] })
    else if (match[3]) parts.push({ kind: 'emphasis', text: match[3] })
    else {
      try {
        const url = new URL(match[5])
        if ((url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password) {
          parts.push({ kind: 'link', text: match[4], href: url.href })
        } else parts.push({ kind: 'text', text: match[0] })
      } catch { parts.push({ kind: 'text', text: match[0] }) }
    }
    start = index + match[0].length
  }
  if (start < text.length) parts.push({ kind: 'text', text: text.slice(start) })
  return parts
}

const blocks = computed(() => {
  const result: Block[] = []
  let code: Extract<Block, { text: string }> | undefined
  for (const line of props.text.split(/\r?\n/)) {
    if (/^\x60{3}(?:[\w-]+)?\s*$/.test(line)) {
      if (code) code = undefined
      else {
        code = { kind: 'code', text: '' }
        result.push(code)
      }
      continue
    }
    if (code) {
      code.text += line + '\n'
      continue
    }
    if (!line.trim()) continue
    const heading = /^(?:#{1,6})\s+(.+)$/.exec(line)
    const quote = /^>\s?(.+)$/.exec(line)
    const bullet = /^\s*([-*+]|\d+\.)\s+(.+)$/.exec(line)
    if (bullet) {
      const kind = /^\d/.test(bullet[1]) ? 'ordered' : 'unordered'
      const previous = result.at(-1)
      if (previous?.kind === kind) previous.items.push(bullet[2])
      else result.push({ kind, items: [bullet[2]] })
    } else if (heading) result.push({ kind: 'heading', text: heading[1] })
    else if (quote) result.push({ kind: 'quote', text: quote[1] })
    else result.push({ kind: 'paragraph', text: line })
  }
  return result
})

const elements = { text: 'span', strong: 'strong', emphasis: 'em', code: 'code' } as const
const blockElements = { paragraph: 'p', heading: 'p', quote: 'blockquote' } as const
</script>

<template>
  <div class="chat-markdown">
    <template v-for="(block, index) in blocks" :key="index">
      <component :is="block.kind === 'ordered' ? 'ol' : 'ul'" v-if="'items' in block">
        <li v-for="(item, i) in block.items" :key="i">
          <template v-for="(part, j) in inline(item)" :key="j">
            <a v-if="part.kind === 'link'" :href="part.href" target="_blank" rel="noopener noreferrer">{{ part.text }}</a>
            <component :is="elements[part.kind]" v-else>{{ part.text }}</component>
          </template>
        </li>
      </component>
      <pre v-else-if="block.kind === 'code'"><code>{{ block.text }}</code></pre>
      <component :is="blockElements[block.kind]" v-else :class="{ 'chat-markdown-heading': block.kind === 'heading' }">
        <template v-for="(part, i) in inline(block.text)" :key="i">
          <a v-if="part.kind === 'link'" :href="part.href" target="_blank" rel="noopener noreferrer">{{ part.text }}</a>
          <component :is="elements[part.kind]" v-else>{{ part.text }}</component>
        </template>
      </component>
    </template>
  </div>
</template>
