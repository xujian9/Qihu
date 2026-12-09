<script setup lang="ts">
import { CircleAlert, CircleCheck, LoaderCircle, X } from 'lucide-vue-next'
import { useFeedback } from '../../stores/feedback'

const feedback = useFeedback()
const icons = { pending: LoaderCircle, success: CircleCheck, error: CircleAlert }
</script>

<template>
  <Teleport to="body">
    <TransitionGroup name="feedback" tag="div" class="feedback-stack" aria-label="操作反馈">
      <div v-for="notice in feedback.notices" :key="notice.id" class="feedback-note" :class="'feedback-' + notice.kind">
        <span class="feedback-icon"><component :is="icons[notice.kind]" :size="19" aria-hidden="true" /></span>
        <div class="feedback-content" :role="notice.kind === 'error' ? 'alert' : 'status'">
          <strong>{{ notice.title }}</strong><p v-if="notice.detail">{{ notice.detail }}</p>
        </div>
        <button v-if="notice.retry" class="btn secondary small" @click="notice.retry?.()">重试</button>
        <button class="icon-btn" :aria-label="'关闭' + notice.title" @click="feedback.dismiss(notice.id)"><X :size="16" /></button>
      </div>
    </TransitionGroup>
  </Teleport>
</template>
