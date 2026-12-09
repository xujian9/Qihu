<script setup lang="ts">
import { ElSkeleton, ElSkeletonItem } from 'element-plus'
</script>

<template>
  <div role="status" aria-label="正在加载照护总览">
    <ElSkeleton animated aria-hidden="true">
      <template #template>
        <div class="dashboard-ghost">
          <div class="ghost-hero panel">
            <ElSkeletonItem variant="circle" style="width: 56px; height: 56px" />
            <div><ElSkeletonItem variant="h1" style="width: 220px; margin-bottom: 8px" /><ElSkeletonItem variant="text" style="width: 320px" /></div>
            <ElSkeletonItem variant="rect" style="height: 40px; border-radius: 12px" />
          </div>
          <div class="kpi-strip">
            <div v-for="item in 4" :key="item" class="kpi-cell"><ElSkeletonItem variant="text" style="width: 72px" /><ElSkeletonItem variant="h1" style="width: 68px; height: 34px" /><ElSkeletonItem variant="text" style="width: 110px" /></div>
          </div>
          <div class="dashboard-grid">
            <div class="ghost-chart panel"><ElSkeletonItem variant="h3" /><ElSkeletonItem variant="rect" style="height: 220px; border-radius: 16px" /></div>
            <div class="ghost-agenda panel"><ElSkeletonItem variant="h3" /><div v-for="item in 4" :key="item"><ElSkeletonItem variant="circle" /><ElSkeletonItem variant="text" /></div></div>
          </div>
          <div class="ghost-ai panel"><ElSkeletonItem variant="h3" /><div><ElSkeletonItem v-for="item in 4" :key="item" variant="rect" style="height: 88px; border-radius: 16px" /></div></div>
        </div>
      </template>
    </ElSkeleton>
  </div>
</template>
