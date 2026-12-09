<script setup lang="ts" generic="T extends string | number">
import { computed, useId } from 'vue'

const props = defineProps<{
  label: string
  options: readonly { value: T; label: string; count?: number }[]
}>()
const value = defineModel<T>({ required: true })
const name = useId()
const selected = computed(() => props.options.findIndex((option) => option.value === value.value))
</script>

<template>
  <fieldset class="segmented" :style="{ '--option-count': options.length, '--selected-index': selected }">
    <legend class="sr-only">{{ label }}</legend>
    <span v-if="selected >= 0" class="segmented-thumb" aria-hidden="true"></span>
    <label v-for="option in options" :key="option.value">
      <input v-model="value" class="segmented-radio" type="radio" :name="name" :value="option.value">
      <span class="segmented-label">{{ option.label }}<small v-if="option.count !== undefined"> {{ option.count }}</small></span>
    </label>
  </fieldset>
</template>
