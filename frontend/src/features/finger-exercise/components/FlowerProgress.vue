<script setup lang="ts">
defineProps<{
  total: number
  completed: number
  currentIndex: number
  flowerName: string
}>()
</script>

<template>
  <div class="flower-bar warm-glass" role="progressbar" :aria-valuenow="completed" :aria-valuemax="total">
    <span class="flower-title">{{ flowerName }} {{ completed }}/{{ total }}</span>
    <div class="flower-row">
      <div
        v-for="idx in total"
        :key="idx"
        class="flower-slot"
        :class="{
          'is-bloomed': idx <= completed,
          'is-current': idx - 1 === currentIndex && idx > completed,
        }"
        :title="`第 ${idx} 节`"
      >
        <svg viewBox="0 0 64 64" class="flower-svg" aria-hidden="true">
          <g class="petals" transform="translate(32,32)">
            <ellipse
              v-for="p in 5"
              :key="p"
              cx="0"
              cy="-14"
              rx="8.5"
              ry="13"
              :transform="`rotate(${(p - 1) * 72})`"
              class="petal"
            />
            <circle cx="0" cy="0" r="7.5" class="stamen" />
          </g>
        </svg>
        <span class="flower-idx">{{ idx }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.flower-bar {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 6px 16px;
  border-radius: 999px;
}

.flower-title {
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 700;
  color: var(--gold-bright);
  white-space: nowrap;
}

.flower-row {
  display: flex;
  align-items: center;
  gap: 5px;
}

.flower-slot {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
}

.flower-svg {
  width: 24px;
  height: 24px;
  overflow: visible;
}

.petal {
  fill: rgba(255, 226, 170, 0.14);
  stroke: rgba(244, 190, 92, 0.36);
  stroke-width: 1.4;
  transform-origin: 0 0;
  transition: fill 420ms var(--ease-spring), stroke 420ms ease;
}

.stamen {
  fill: rgba(244, 190, 92, 0.38);
  transition: fill 420ms ease;
}

.flower-slot.is-current .flower-svg {
  animation: bud-breathe 1.6s ease-in-out infinite;
}

.flower-slot.is-current .petal {
  fill: rgba(244, 182, 73, 0.45);
  stroke: var(--gold-main);
}

.flower-slot.is-bloomed .flower-svg {
  animation: bloom-pop 680ms var(--ease-spring) both;
  filter: drop-shadow(0 0 10px rgba(244, 182, 73, 0.72));
}

.flower-slot.is-bloomed .petal {
  fill: #fff3d1;
  stroke: #e5902c;
}

.flower-slot.is-bloomed .stamen {
  fill: #e27422;
}

.flower-idx {
  font-size: 11px;
  line-height: 1;
  font-weight: 600;
  color: var(--ink-muted);
}

.flower-slot.is-bloomed .flower-idx,
.flower-slot.is-current .flower-idx {
  color: var(--ink-primary);
}

@keyframes bloom-pop {
  0% {
    transform: scale(0.5) rotate(-25deg);
  }
  65% {
    transform: scale(1.22) rotate(8deg);
  }
  100% {
    transform: scale(1) rotate(0deg);
  }
}

@keyframes bud-breathe {
  0%,
  100% {
    transform: scale(0.95);
  }
  50% {
    transform: scale(1.08);
  }
}
</style>
