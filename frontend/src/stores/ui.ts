import { defineStore } from 'pinia'

export type ElderScale = 'standard' | 'large' | 'xlarge'

const scaleOrder: ElderScale[] = ['standard', 'large', 'xlarge']
export const elderScaleLabels: Record<ElderScale, string> = {
  standard: '标准字号',
  large: '大字模式',
  xlarge: '特大字号',
}

function readElderScale(): ElderScale {
  const saved = localStorage.getItem('qihu-elder-scale')
  return saved === 'large' || saved === 'xlarge' ? saved : 'standard'
}

export const useUi = defineStore('ui', {
  state: () => ({
    dark: localStorage.getItem('qihu-theme') === 'dark',
    railExpanded: localStorage.getItem('qihu-navigation') !== 'compact',
    mobile: false,
    elderScale: readElderScale(),
  }),
  actions: {
    toggleRail() {
      this.railExpanded = !this.railExpanded
      localStorage.setItem('qihu-navigation', this.railExpanded ? 'expanded' : 'compact')
    },
    theme() {
      this.dark = !this.dark
      localStorage.setItem('qihu-theme', this.dark ? 'dark' : 'light')
    },
    cycleElderScale() {
      const next = scaleOrder[(scaleOrder.indexOf(this.elderScale) + 1) % scaleOrder.length]
      this.setElderScale(next)
    },
    setElderScale(scale: ElderScale) {
      this.elderScale = scale
      localStorage.setItem('qihu-elder-scale', scale)
    },
  },
})
