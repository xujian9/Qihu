import { createRouter, createWebHistory } from 'vue-router'
import type { Pinia } from 'pinia'
import { useSession } from '../stores/session'
import type { Role } from '../types'
import { mockMode } from '../api'

export const destinations: Record<Role, string> = { family: '/family/dashboard', elder: '/elder/chat', admin: '/admin/models' }
const workspaceRoles: Role[] = ['family', 'admin']
const researchRoles: Role[] = ['admin']
const care = (title: string, roles = workspaceRoles) => ({ title, roles, section: '家属照护' })
const research = (title: string, roles = workspaceRoles) => ({ title, roles, section: 'AI 与数据' })
const system = (title: string, roles = researchRoles) => ({ title, roles, section: '系统管理' })

export function makeRouter(pinia: Pinia) {
  const router = createRouter({
    history: createWebHistory(),
    scrollBehavior(to, from, savedPosition) {
      if (savedPosition) return savedPosition
      if (to.path === from.path && to.hash === from.hash) return false
      return to.hash ? { el: to.hash, top: 84 } : { top: 0 }
    },
    routes: [
      { path: '/', redirect: () => destinations[useSession(pinia).account?.role || 'family'] },
      { path: '/login', component: () => import('../views/access/Login.vue'), meta: { title: '登录' } },
      {
        path: '/elder',
        redirect: '/elder/chat',
        component: () => import('../layouts/ElderLayout.vue'),
        children: [
          { path: 'finger-exercise', name: 'elder-finger-exercise', component: () => import('../views/companion/ElderFingerExercise.vue'), meta: { title: '跟着老歌动手指', roles: ['elder'], elder: true } },
          { path: 'chat', name: 'elder-home', component: () => import('../views/companion/Companion.vue'), meta: { title: '居家陪伴', roles: ['elder'], elder: true } },
          { path: 'companion', name: 'elder-companion', component: () => import('../views/companion/ElderCompanionChat.vue'), meta: { title: 'AI 陪伴聊天', roles: ['elder'], elder: true } },
          { path: 'media', name: 'elder-media', component: () => import('../views/companion/ElderMedia.vue'), meta: { title: '图片与视频陪伴', roles: ['elder'], elder: true } },
        ],
      },
      {
        path: '/workspace', redirect: '/', component: () => import('../layouts/WorkspaceLayout.vue'), children: [
          { path: '/family/dashboard', component: () => import('../views/dashboard/Dashboard.vue'), meta: care('照护总览') },
          { path: '/family/elders/:id', component: () => import('../views/elders/Profile.vue'), meta: care('老人档案') },
          { path: '/family/album', component: () => import('../views/album/FamilyAlbum.vue'), meta: care('家庭相册管理', ['family']) },
          { path: '/family/reminders', component: () => import('../views/elders/Reminders.vue'), meta: care('生活提醒') },
          ...(!mockMode ? [{ path: '/family/care-plans', component: () => import('../views/elders/CarePlans.vue'), meta: care('照护计划', ['family']) }] : []),
          { path: '/family/sensors', component: () => import('../views/sensors/Sensors.vue'), meta: care('多模态感知') },
          { path: '/family/agents', component: () => import('../views/agents/Agents.vue'), meta: care('AI 照护中心') },
          { path: '/family/alerts', component: () => import('../views/alerts/Alerts.vue'), meta: care('智能预警') },
          { path: '/family/voice-consents', component: () => import('../views/voices/Voices.vue'), meta: care('亲属声音管理') },
          { path: '/knowledge', component: () => mockMode ? import('../views/knowledge/Knowledge.vue') : import('../views/knowledge/MedicalKnowledge.vue'), meta: research('RAG 知识库') },
          { path: '/family/memories', alias: '/memory', component: () => import('../views/memory/Memory.vue'), meta: research('长期记忆') },
          { path: '/admin/models', component: () => import('../views/training/Training.vue'), meta: research('模型训练') },
          { path: '/admin/experiments', component: () => import('../views/agents/Experiments.vue'), meta: research('Agent 实验评测') },
          { path: '/family/dialect', component: () => import('../views/dialect/Dialect.vue'), meta: research('方言识别中心') },
          { path: '/admin/users', component: () => import('../views/system/System.vue'), meta: system('账号管理') },
          { path: '/admin/logs', component: () => import('../views/system/System.vue'), meta: system('操作日志') },
          { path: '/settings/privacy', component: () => import('../views/system/System.vue'), meta: system('隐私与设置', workspaceRoles) },
        ],
      },
      { path: '/:pathMatch(.*)*', redirect: '/' },
    ],
  })
  router.beforeEach(async (to) => {
    const session = useSession(pinia)
    await session.restore()
    const roles = to.meta.roles as Role[] | undefined
    if (!roles) return
    const account = session.account
    if (!account || !roles.includes(account.role)) return { path: '/login', query: { role: roles[0], next: to.fullPath, blocked: '1' } }
  })
  router.afterEach((to) => { document.title = '栖护 · ' + String(to.meta.title || '居家照护') })
  return router
}
