<script setup lang="ts">
import { ref } from 'vue'
import { KeyRound, UserPlus } from 'lucide-vue-next'
import { errorMessage } from '../../api'
import { care } from '../../api/care'
import { useSession } from '../../stores/session'

const session = useSession()
const name = ref('')
const token = ref('')
const busy = ref(false)
const problem = ref('')

async function submit(kind: 'create' | 'join') {
  busy.value = true
  problem.value = ''
  try {
    const id = kind === 'create' ? (await care.createElder(name.value.trim())).id : (await care.redeem(token.value.trim())).elderId
    await session.refreshElders()
    if (id) session.selectElder(id)
  } catch (error) { problem.value = errorMessage(error) }
  finally { busy.value = false }
}
</script>

<template>
  <section class="setup-shell stack">
    <header class="setup-head">
      <h1>开启家庭照护档案</h1>
      <p class="muted">新建一位家中长辈的照护档案，或输入家人分享的邀请码加入已有档案。</p>
    </header>

    <div class="two-col">
      <section v-if="session.account?.role === 'family'" class="panel setup-card">
        <span class="icon-box"><UserPlus :size="20" /></span>
        <h2>创建新的老人档案</h2>
        <p class="muted">作为主照护家属，为长辈建立档案后即可管理日程、相册、记忆与预警。</p>
        <form class="form mt-2" @submit.prevent="submit('create')">
          <label>老人称呼<input v-model="name" placeholder="例如：林阿姨" required maxlength="60" /></label>
          <div><button class="btn primary" :disabled="busy">创建老人档案</button></div>
        </form>
      </section>

      <section class="panel setup-card">
        <span class="icon-box"><KeyRound :size="20" /></span>
        <h2>通过邀请码绑定档案</h2>
        <p class="muted">如果已有家庭成员创建了档案，请输入 24 小时内有效的一次性邀请码。</p>
        <form class="form mt-2" @submit.prevent="submit('join')">
          <label>家属邀请码<input v-model="token" placeholder="粘贴邀请码" required minlength="32" maxlength="100" /></label>
          <div><button class="btn secondary" :disabled="busy">验证并绑定档案</button></div>
        </form>
      </section>
    </div>

    <p v-if="problem" class="inline-notice risk" role="alert">{{ problem }}</p>
  </section>
</template>

<style scoped>
.setup-shell { max-width: 880px; margin-inline: auto; padding-block: 12px; }
.setup-head { display: grid; gap: 6px; }
.setup-head h1 { font-size: clamp(26px, 3vw, 34px); font-weight: 740; letter-spacing: -.03em; }
.setup-card { display: grid; gap: 10px; align-content: start; }
.setup-card h2 { font-size: 18px; font-weight: 700; margin-top: 4px; }
.setup-card > p { font-size: 13.5px; line-height: 1.55; }
</style>
