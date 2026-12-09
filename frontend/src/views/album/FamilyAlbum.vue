<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Calendar, CheckCircle2, ImagePlus, Images, Pencil, Sparkles, Star, Trash2, Users } from 'lucide-vue-next'
import { errorMessage, mockMode } from '../../api'
import { albumStorageKey, changeAlbum, fetchAlbum } from '../../api/familyAlbum'
import EmptyState from '../../components/common/EmptyState.vue'
import FamilyPhotoInformation from '../../components/common/FamilyPhotoInformation.vue'
import Modal from '../../components/common/Modal.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import { photoFileTypes, photoPreview } from '../../composables/photoPreview'
import { albumLimit, photoDate, photoPeopleLimit } from '../../domain/familyPhoto'
import { useFeedback } from '../../stores/feedback'
import { useSession } from '../../stores/session'
import type { AlbumAction, FamilyAlbum, FamilyPhoto, FamilyPhotoDraft } from '../../types/album'

const session = useSession()
const feedback = useFeedback()
const album = ref<FamilyAlbum>({ photos: [], homepageId: null })
const editing = ref<{ id?: string; photo: FamilyPhotoDraft }>()
const previewId = ref<string>()
const removing = ref<FamilyPhoto>()
const statusFilter = ref<'all' | 'confirmed' | 'pending'>('all')
const processing = ref(false)
const formError = ref('')
const loadError = ref('')
const saving = ref(false)
const limit = mockMode ? albumLimit : 20
const verified = computed(() => session.data?.memories.filter((item) => item.status === '已核实') || [])
const selected = computed(() => album.value.photos.find((item) => item.id === previewId.value))
const homepagePhoto = computed(() => album.value.photos.find((item) => item.id === album.value.homepageId))
const photos = computed(() => [...album.value.photos].sort((a, b) => Number(b.id === album.value.homepageId) - Number(a.id === album.value.homepageId)))
const visiblePhotos = computed(() => {
  if (statusFilter.value === 'confirmed') return photos.value.filter((item) => item.confirmed)
  if (statusFilter.value === 'pending') return photos.value.filter((item) => !item.confirmed)
  return photos.value
})
const confirmedCount = computed(() => photos.value.filter((item) => item.confirmed).length)

async function reload() {
  if (!session.account) return
  const epoch = session.epoch
  loadError.value = ''
  try { const data = await fetchAlbum(session.account); if (session.epoch === epoch) album.value = data }
  catch (reason) { if (session.epoch === epoch) loadError.value = errorMessage(reason) }
}

function sync(event: StorageEvent) {
  if (session.account?.elderId && (event.key === null || event.key === albumStorageKey(session.account.elderId))) reload()
}

onMounted(() => { reload(); window.addEventListener('storage', sync) })
onUnmounted(() => window.removeEventListener('storage', sync))

function edit(photo?: FamilyPhoto) {
  previewId.value = undefined
  formError.value = ''
  editing.value = {
    id: photo?.id,
    photo: {
      title: photo?.title ?? '', imageUrl: photo?.imageUrl ?? '', takenOn: photo?.takenOn ?? '', story: photo?.story ?? '',
      people: photo?.people.map((person) => ({ ...person })) ?? [], confirmed: false,
      memoryIds: photo?.memoryIds.filter((id) => verified.value.some((item) => item.id === id)) ?? [],
    },
  }
}

async function choose(event: Event) {
  const fileInput = event.target as HTMLInputElement
  const file = fileInput.files?.[0]
  fileInput.value = ''
  const draft = editing.value?.photo
  if (!file || !draft) return
  formError.value = ''
  processing.value = true
  try {
    const imageUrl = await photoPreview(file)
    if (draft.imageUrl) {
      draft.people = []
      draft.memoryIds = []
      draft.takenOn = ''
      draft.story = ''
    }
    draft.imageUrl = imageUrl
    draft.confirmed = false
  } catch (reason) { formError.value = errorMessage(reason) }
  finally { processing.value = false }
}

async function change(action: AlbumAction, title: string) {
  if (!session.account || saving.value) return false
  const epoch = session.epoch
  saving.value = true
  try {
    const data = await changeAlbum(session.account, action)
    if (session.epoch !== epoch) return false
    album.value = data
    feedback.show({ kind: 'success', title })
    return true
  } catch (reason) {
    if (session.epoch !== epoch) return false
    if (action.type === 'save') formError.value = errorMessage(reason)
    else feedback.show({ kind: 'error', title: '操作未完成', detail: errorMessage(reason) })
    return false
  } finally { saving.value = false }
}

async function save() {
  if (!editing.value) return
  const { id, photo } = editing.value
  if (await change({ type: 'save', id, photo }, photo.confirmed ? '照片和家属确认信息已保存' : '照片已保存为待确认')) editing.value = undefined
}

function setHomepage(photo: FamilyPhoto) {
  const displaying = album.value.homepageId === photo.id
  change({ type: 'homepage', id: displaying ? null : photo.id }, displaying ? '已取消首页展示' : '已设为老人首页照片')
}

async function remove() {
  if (removing.value && await change({ type: 'remove', id: removing.value.id }, '照片已从相册删除')) removing.value = undefined
}
</script>

<template>
  <div class="stack">
    <PageHeader title="家庭相册管理" :description="`为${session.data?.person.name || '家中老人'}整理熟悉的面孔、珍贵合照与背后的故事。`">
      <button type="button" class="btn primary" :disabled="photos.length >= limit || Boolean(loadError) || saving" @click="edit()"><ImagePlus :size="17" aria-hidden="true" />上传照片</button>
    </PageHeader>

    <!-- Featured Homepage Photo Spotlight -->
    <section v-if="homepagePhoto && !loadError" class="album-spotlight" aria-label="老人首页当前展示照片">
      <button type="button" class="spotlight-media" :aria-label="`预览首页照片：${homepagePhoto.title}`" @click="previewId = homepagePhoto.id">
        <img :src="homepagePhoto.imageUrl" alt="" />
      </button>
      <div class="spotlight-body">
        <div class="row">
          <Tag tone="ok" dot><Sparkles :size="12" />老人端首页展示中</Tag>
          <Tag v-if="homepagePhoto.sample">虚构样例</Tag>
        </div>
        <h2>{{ homepagePhoto.title }}</h2>
        <p class="spotlight-story">{{ homepagePhoto.story || '已设为老人端首页展示照片，老人打开页面即可看到这张熟悉的全家福。' }}</p>
        <div class="spotlight-meta">
          <span><Calendar :size="13" />{{ photoDate(homepagePhoto.takenOn) || '拍摄日期未填写' }}</span>
          <span><Users :size="13" />{{ homepagePhoto.people.length ? homepagePhoto.people.map((p) => p.name || p.relation).filter(Boolean).join('、') : '未标注人物' }}</span>
        </div>
        <div class="row mt-1">
          <button type="button" class="btn secondary small" @click="previewId = homepagePhoto.id"><Images :size="14" />大图预览</button>
          <button type="button" class="btn secondary small" @click="edit(homepagePhoto)"><Pencil :size="14" />编辑资料</button>
          <button type="button" class="link-text" @click="setHomepage(homepagePhoto)">取消首页展示</button>
        </div>
      </div>
    </section>

    <Panel title="家庭照片库" :description="`${photos.length} / ${limit} 张 · ${confirmedCount} 张已确认 · 可任选 1 张在老人首页展示`">
      <template #actions>
        <div class="album-tabs" role="tablist" aria-label="筛选照片状态">
          <button type="button" :class="{ 'is-active': statusFilter === 'all' }" @click="statusFilter = 'all'">全部 {{ photos.length }}</button>
          <button type="button" :class="{ 'is-active': statusFilter === 'confirmed' }" @click="statusFilter = 'confirmed'">已确认 {{ confirmedCount }}</button>
          <button type="button" :class="{ 'is-active': statusFilter === 'pending' }" @click="statusFilter = 'pending'">待确认 {{ photos.length - confirmedCount }}</button>
        </div>
        <Tag v-if="mockMode" tone="info" dot>本机演示</Tag>
      </template>

      <p v-if="loadError" class="inline-notice risk" role="alert">{{ loadError }} <button class="link-text" @click="reload">重新打开</button></p>
      <template v-else>
        <p class="album-privacy">{{ mockMode ? '照片副本仅保存在当前浏览器。' : '照片按老人档案授权访问。' }}请选用获准分享的照片，核对人物信息与展示许可后再设为首页。</p>
        <ul v-if="visiblePhotos.length" class="album-grid">
          <li v-for="photo in visiblePhotos" :key="photo.id" class="album-card" :class="{ 'is-featured': photo.id === album.homepageId }">
            <button type="button" class="album-photo-button" :aria-label="`预览照片：${photo.title}`" @click="previewId = photo.id">
              <img :src="photo.imageUrl" alt="" loading="lazy" />
              <div class="album-photo-badges">
                <Tag v-if="photo.id === album.homepageId" tone="ok" dot>首页展示</Tag>
                <Tag :tone="photo.confirmed ? 'ok' : 'warn'">{{ photo.confirmed ? '已确认' : '待确认' }}</Tag>
              </div>
              <span class="album-preview-pill"><Images :size="14" aria-hidden="true" /> 预览</span>
            </button>
            <div class="album-card-body">
              <div class="album-card-top">
                <h3>{{ photo.title }}</h3>
                <Tag v-if="photo.sample">样例</Tag>
              </div>
              <p class="album-card-meta">{{ photoDate(photo.takenOn) || '日期未填写' }} · {{ photo.people.length }} 位人物</p>
              <div v-if="photo.people.length" class="album-people-chips">
                <span v-for="(person, idx) in photo.people.slice(0, 4)" :key="idx" class="album-person-chip">
                  {{ person.name || '未命名' }}<small v-if="person.relation"> · {{ person.relation }}</small>
                </span>
              </div>
              <div class="album-card-actions">
                <button type="button" class="btn secondary small" :disabled="!photo.confirmed" @click="setHomepage(photo)">
                  <Star :size="14" aria-hidden="true" />{{ photo.id === album.homepageId ? '取消首页' : '设为首页' }}
                </button>
                <button type="button" class="link-text" @click="edit(photo)"><Pencil :size="14" aria-hidden="true" />编辑</button>
                <button type="button" class="link-text danger-link" @click="removing = photo"><Trash2 :size="14" aria-hidden="true" />删除</button>
              </div>
            </div>
          </li>
        </ul>
        <EmptyState v-else :title="photos.length ? '当前筛选下没有照片' : '相册还是空的'" :detail="photos.length ? '试试切换到「全部」查看。' : '上传一张合照，记录照片中的人物和故事。'" />
      </template>
    </Panel>

    <Modal v-if="editing" :title="editing.id ? '编辑家庭照片' : '上传家庭照片'" submit="保存照片" :busy="processing || saving" @close="editing = undefined" @submit="save">
      <img v-if="editing.photo.imageUrl" class="album-editor-image" :src="editing.photo.imageUrl" alt="待保存的照片预览" />
      <label>{{ editing.photo.imageUrl ? '替换照片' : '选择照片' }}<input type="file" :accept="photoFileTypes" :disabled="processing" @change="choose" /></label>
      <p class="muted">支持 JPG、PNG 和 WebP，最大 12 MB。替换后请重新填写人物和照片回忆。</p>
      <div class="form-grid"><label>照片标题<input v-model="editing.photo.title" required maxlength="60" /></label><label>拍摄日期<input v-model="editing.photo.takenOn" type="date" /></label></div>
      <label>照片故事<textarea v-model="editing.photo.story" rows="3" maxlength="500" /></label>
      <fieldset class="album-people">
        <legend>照片里的人</legend>
        <div v-for="(person, index) in editing.photo.people" :key="index" class="album-person">
          <label>姓名<input v-model="person.name" maxlength="36" /></label><label>与老人的关系<input v-model="person.relation" maxlength="30" placeholder="例如：女儿" /></label>
          <button type="button" class="icon-btn" :aria-label="`移除第 ${index + 1} 位人物`" @click="editing.photo.people.splice(index, 1)"><Trash2 :size="17" aria-hidden="true" /></button>
        </div>
        <button type="button" class="btn secondary small" :disabled="editing.photo.people.length >= photoPeopleLimit" @click="editing.photo.people.push({ name: '', relation: '' })">添加人物</button>
      </fieldset>
      <fieldset v-if="verified.length" class="album-people">
        <legend>关联已核实的记忆（选填，最多 3 条）</legend>
        <label v-for="memory in verified" :key="memory.id" class="check"><input v-model="editing.photo.memoryIds" type="checkbox" :value="memory.id" :disabled="editing.photo.memoryIds.length >= 3 && !editing.photo.memoryIds.includes(memory.id)" />{{ memory.title }}</label>
      </fieldset>
      <label class="check"><input v-model="editing.photo.confirmed" type="checkbox" />我已核对照片资料，并确认老人可以查看这张照片。</label>
      <p v-if="formError" class="inline-notice risk" role="alert">{{ formError }}</p>
    </Modal>

    <Modal v-if="selected" :title="selected.title" @close="previewId = undefined">
      <img class="album-editor-image" :src="selected.imageUrl" alt="家庭照片预览" />
      <div class="row"><Tag :tone="selected.confirmed ? 'ok' : 'warn'"><CheckCircle2 v-if="selected.confirmed" :size="12" />{{ selected.confirmed ? '家属已确认' : '待家属确认' }}</Tag><Tag v-if="selected.sample">虚构样例</Tag></div>
      <FamilyPhotoInformation :photo="selected" />
    </Modal>

    <Modal v-if="removing" title="删除家庭照片" submit="确认删除" :busy="saving" @close="removing = undefined" @submit="remove">
      <p>「{{ removing.title }}」将从相册移除。若它正在首页展示，首页会同时清空这张照片。</p>
    </Modal>
  </div>
</template>

<style scoped>
.album-spotlight {
  display: grid;
  grid-template-columns: minmax(220px, 320px) minmax(0, 1fr);
  gap: 24px;
  align-items: center;
  padding: 20px 24px;
  border-radius: 26px;
  background: var(--surface);
  border: 1px solid var(--line);
  box-shadow: var(--shadow);
}
.spotlight-media {
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 18px;
  overflow: hidden;
  background: var(--surface-soft);
}
.spotlight-media img { width: 100%; aspect-ratio: 3 / 2; object-fit: cover; transition: transform 240ms var(--ease-ui); }
.spotlight-media:hover img { transform: scale(1.03); }
.spotlight-body { display: grid; gap: 10px; min-width: 0; }
.spotlight-body h2 { font-size: clamp(20px, 2.2vw, 26px); font-weight: 740; letter-spacing: -.025em; }
.spotlight-story { color: var(--subtle); font-size: 14px; line-height: 1.65; }
.spotlight-meta { display: flex; flex-wrap: wrap; gap: 14px; color: var(--muted); font-size: 12.5px; }
.spotlight-meta span { display: inline-flex; align-items: center; gap: 5px; }

.album-tabs { display: inline-flex; padding: 3px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--line); }
.album-tabs button { border: 0; background: transparent; padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 620; color: var(--muted); transition: background 150ms, color 150ms; }
.album-tabs button.is-active { background: var(--surface); color: var(--ink); box-shadow: var(--shadow-soft); }

.album-privacy { color: var(--muted); font-size: 13px; margin-bottom: 18px; }
.album-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); gap: 18px; list-style: none; padding: 0; margin: 0; }
.album-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 20px;
  overflow: hidden;
  box-shadow: var(--shadow-soft);
  transition: transform 180ms var(--ease-ui), box-shadow 180ms var(--ease-ui), border-color 180ms;
}
.album-card:hover { transform: translateY(-2px); border-color: var(--line-strong); box-shadow: var(--shadow-hover); }
.album-card.is-featured { border-color: var(--ink); }
.album-photo-button { width: 100%; display: block; position: relative; padding: 0; border: 0; background: var(--surface-soft); overflow: hidden; }
.album-photo-button img { width: 100%; aspect-ratio: 3 / 2; object-fit: cover; transition: transform 240ms var(--ease-ui); }
.album-photo-button:hover img { transform: scale(1.03); }
.album-photo-badges { position: absolute; top: 10px; left: 10px; display: flex; flex-wrap: wrap; gap: 6px; }
.album-preview-pill {
  position: absolute;
  bottom: 10px;
  right: 10px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(20, 20, 22, 0.72);
  color: #ffffff;
  backdrop-filter: blur(8px);
  font-size: 12px;
  font-weight: 600;
}
.album-card-body { display: flex; flex-direction: column; flex: 1; gap: 8px; padding: 15px 16px 16px; }
.album-card-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.album-card-top h3 { font-size: 16px; font-weight: 700; overflow-wrap: anywhere; }
.album-card-meta { color: var(--muted); font-size: 12.5px; }
.album-people-chips { display: flex; flex-wrap: wrap; gap: 5px; }
.album-person-chip { padding: 3px 9px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--line); font-size: 11.5px; color: var(--subtle); }
.album-person-chip small { color: var(--muted); }
.album-card-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: auto; padding-top: 10px; border-top: 1px solid var(--line); }

.album-editor-image { width: 100%; max-height: 310px; object-fit: contain; border-radius: var(--radius-sm); background: var(--surface-soft); }
.album-people { display: grid; justify-items: start; gap: var(--space-1); min-width: 0; padding: 8px 0 0; border: 0; }
.album-people legend { font-weight: 700; }
.album-people .check { overflow-wrap: anywhere; }
.album-people input[type="checkbox"] { flex-shrink: 0; }
.album-person { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)) auto; align-items: end; gap: var(--space-1); width: 100%; }
.album-person > label { min-width: 0; }

@media (max-width: 780px) {
  .album-spotlight { grid-template-columns: 1fr; padding: 18px; }
}
</style>
