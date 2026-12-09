<script setup lang="ts">
import { photoDate } from '../../domain/familyPhoto'
import type { FamilyPhotoDraft } from '../../types/album'

defineProps<{ photo: FamilyPhotoDraft }>()
</script>

<template>
  <div class="photo-information">
    <p v-if="photo.takenOn" class="photo-information-date">拍摄于 <time :datetime="photo.takenOn">{{ photoDate(photo.takenOn) }}</time></p>
    <section v-if="photo.people.length">
      <h2>照片里的人</h2>
      <ul><li v-for="(person, index) in photo.people" :key="index"><strong>{{ person.name }}</strong><span>{{ person.relation }}</span></li></ul>
    </section>
    <section v-if="photo.story">
      <h2>照片背后的故事</h2><p>{{ photo.story }}</p>
    </section>
    <p v-if="!photo.takenOn && !photo.people.length && !photo.story">家人还没有为这张照片补充回忆。</p>
  </div>
</template>

<style scoped>
.photo-information { display: grid; gap: var(--space-2); min-width: 0; }
.photo-information h2 { font-size: 1.08em; font-weight: 750; margin-bottom: var(--space-1); }
.photo-information p, .photo-information li { overflow-wrap: anywhere; }
.photo-information p { white-space: pre-wrap; }
.photo-information-date { color: var(--muted); }
.photo-information ul { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: var(--space-1); }
.photo-information li { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; min-width: 0; padding: 6px 10px; background: var(--surface-soft); border: 1px solid var(--line); border-radius: var(--radius-sm); }
.photo-information li span { color: var(--muted); }
</style>
