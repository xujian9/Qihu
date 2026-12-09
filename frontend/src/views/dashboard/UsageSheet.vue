<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import { exampleCompanionUsage } from '../../mocks/study'

const emit = defineEmits<{ close: [] }>()
const sheet = ref<HTMLDialogElement>()
const usage = exampleCompanionUsage
const total = usage.months.reduce((sum, used) => sum + used, 0)
const percent = (used: number, allowance: number) => Math.round(used / allowance * 100)

function backdropClick(event: MouseEvent) {
  if (event.target !== sheet.value) return
  const bounds = sheet.value.getBoundingClientRect()
  if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) sheet.value.close()
}

onMounted(() => sheet.value?.showModal())
onBeforeUnmount(() => sheet.value?.close())
</script>

<template>
  <Teleport to="body">
    <dialog ref="sheet" class="usage-sheet" aria-labelledby="usage-title" @close="emit('close')" @click="backdropClick">
      <header class="usage-head"><div><h2 id="usage-title">年度陪伴使用</h2><p>1–12 月 · 演示数据</p></div><button class="icon-btn" aria-label="关闭年度使用" autofocus @click="sheet?.close()"><X :size="20" /></button></header>
      <div class="usage-summary"><div><p>累计陪伴时长</p><strong><AnimatedNumber :value="total" /><small> 分钟</small></strong></div><p>每月 {{ usage.monthlyAllowance }} 分钟演示额度</p></div>
      <ol class="usage-months" aria-label="各月陪伴时长使用比例">
        <li v-for="(used, month) in usage.months" :key="month" :style="{ '--month-index': month, '--used-ratio': used / usage.monthlyAllowance }">
          <time>{{ month + 1 }} 月</time><div class="usage-track" aria-hidden="true"><span></span></div>
          <strong :title="used + ' / ' + usage.monthlyAllowance + ' 分钟'">{{ percent(used, usage.monthlyAllowance) }}%</strong>
        </li>
      </ol>
      <p class="usage-total"><span>已使用比例</span><strong>全年样例额度 {{ percent(total, usage.monthlyAllowance * usage.months.length) }}%</strong></p>
    </dialog>
  </Teleport>
</template>
