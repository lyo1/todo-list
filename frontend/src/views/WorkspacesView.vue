<script setup lang="ts">
import { ref, reactive, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import {
  listWorkspaces,
  createWorkspace,
  updateWorkspace,
  deleteWorkspace,
  reorderWorkspaces,
  type Workspace,
} from '../api/workspaces'
import {
  listProjects,
  listSharedProjects,
  createProject,
  updateProject,
  deleteProject,
  uploadCover,
  ROLE_LABELS,
  type Project,
  type ProjectRole,
} from '../api/projects'
import { withBase } from '../api/client'
import { authState, clearAuth, fetchUser } from '../stores/auth'

const router = useRouter()

// ---- 数据 ----
const workspaces = ref<Workspace[]>([])
// 别人邀请我协作的项目
const sharedProjects = ref<Project[]>([])
const projectsMap = reactive<Record<number, Project[]>>({})
const loadedWs = ref<Set<number>>(new Set())
const expandedWs = ref<Set<number>>(new Set())

// ---- 工作区 ----
const showAddWs = ref(false)
const newWsName = ref('')
const addingWs = ref(false)
const editingWsId = ref<number | null>(null)
const editingWsName = ref('')

// ---- 项目（按工作区）----
const editingProjectId = ref<number | null>(null)
const editingProjectName = ref('')

// ---- 创建项目弹窗 ----
const showCreateModal = ref(false)
const createForWsId = ref<number | null>(null)
const creating = ref(false)
const createForm = reactive({
  name: '',
  description: '',
  coverFile: null as File | null,
  coverPreview: '',
})
const coverInput = ref<HTMLInputElement | null>(null)

function coverUrl(p: Project): string {
  return p.cover ? withBase(p.cover) : '/default-cover.svg'
}

function roleText(role: ProjectRole | null): string {
  return role ? ROLE_LABELS[role] : ''
}

function isExpanded(wsId: number) {
  return expandedWs.value.has(wsId)
}

async function loadWorkspaces() {
  const { data } = await listWorkspaces()
  workspaces.value = data
}

async function loadSharedProjects() {
  const { data } = await listSharedProjects()
  sharedProjects.value = data
}

async function loadProjects(wsId: number) {
  const { data } = await listProjects(wsId)
  projectsMap[wsId] = data
  loadedWs.value.add(wsId)
}

async function toggleExpand(ws: Workspace) {
  if (isExpanded(ws.id)) {
    expandedWs.value.delete(ws.id)
    return
  }
  expandedWs.value.add(ws.id)
  if (!loadedWs.value.has(ws.id)) {
    await loadProjects(ws.id)
  }
}

// ---- 工作区 CRUD ----
async function handleAddWs() {
  const name = newWsName.value.trim()
  if (!name) return
  addingWs.value = true
  try {
    await createWorkspace(name)
    newWsName.value = ''
    showAddWs.value = false
    await loadWorkspaces()
  } finally {
    addingWs.value = false
  }
}

function startEditWs(ws: Workspace) {
  editingWsId.value = ws.id
  editingWsName.value = ws.name
}
async function saveEditWs() {
  const id = editingWsId.value
  const name = editingWsName.value.trim()
  if (id === null || !name) {
    editingWsId.value = null
    return
  }
  try {
    await updateWorkspace(id, name)
  } finally {
    editingWsId.value = null
    await loadWorkspaces()
  }
}
function cancelEditWs() {
  editingWsId.value = null
}

async function handleDeleteWs(ws: Workspace) {
  // 默认工作区不可删除，后端也会拦，这里直接挡掉
  if (ws.is_default) return
  const count = (projectsMap[ws.id] || []).length
  const moveTip = count
    ? `其中的 ${count} 个项目不会被删除，会自动移动到默认工作区。`
    : '其下暂无项目。'
  if (!confirm(`确定删除工作区「${ws.name}」吗？${moveTip}`)) return
  await deleteWorkspace(ws.id)
  delete projectsMap[ws.id]
  loadedWs.value.delete(ws.id)
  expandedWs.value.delete(ws.id)
  await loadWorkspaces()
  // 项目已迁入默认工作区，刷新它的项目列表
  const defaultWs = workspaces.value.find((w) => w.is_default)
  if (defaultWs) {
    expandedWs.value.add(defaultWs.id)
    await loadProjects(defaultWs.id)
  }
}

// ---- 工作区排序拖拽（默认工作区同样可以拖动）----
const dragWsId = ref<number | null>(null)
const dragOverWsId = ref<number | null>(null)
const dragOverWsPos = ref<'before' | 'after' | null>(null)
let wsReorderGen = 0

function clearWsDragState() {
  dragWsId.value = null
  dragOverWsId.value = null
  dragOverWsPos.value = null
}

function onWsDragStart(ws: Workspace, e: DragEvent) {
  dragWsId.value = ws.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(ws.id))
  }
}

function onWsDragOver(ws: Workspace, e: DragEvent) {
  if (dragWsId.value === null) return
  e.preventDefault()
  if (dragWsId.value === ws.id) {
    dragOverWsId.value = null
    dragOverWsPos.value = null
    return
  }
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  dragOverWsId.value = ws.id
  dragOverWsPos.value = e.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
}

function onWsDrop(ws: Workspace, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  const fromId = dragWsId.value
  const pos = dragOverWsPos.value
  clearWsDragState()
  if (fromId === null || fromId === ws.id || pos === null) return
  void moveWorkspace(fromId, ws.id, pos)
}

function onWsDragEnd() {
  clearWsDragState()
}

function moveWorkspace(fromId: number, targetId: number, pos: 'before' | 'after') {
  const list = [...workspaces.value]
  const fromIdx = list.findIndex((w) => w.id === fromId)
  if (fromIdx === -1) return
  const [moved] = list.splice(fromIdx, 1)
  let targetIdx = list.findIndex((w) => w.id === targetId)
  if (targetIdx === -1) return
  if (pos === 'after') targetIdx += 1
  list.splice(targetIdx, 0, moved)
  void persistWsOrder(list)
}

async function persistWsOrder(list: Workspace[]) {
  const gen = ++wsReorderGen
  const snapshot = workspaces.value
  workspaces.value = list // 乐观更新
  try {
    const { data } = await reorderWorkspaces(list.map((w) => w.id))
    if (gen === wsReorderGen) workspaces.value = data
  } catch {
    if (gen === wsReorderGen) {
      workspaces.value = snapshot
      await loadWorkspaces()
    }
  }
}

// ---- 项目 CRUD ----
function openCreateModal(wsId: number) {
  createForWsId.value = wsId
  createForm.name = ''
  createForm.description = ''
  resetCreateForm()
  showCreateModal.value = true
}
function closeCreateModal() {
  if (creating.value) return
  resetCreateForm()
  showCreateModal.value = false
}
function resetCreateForm() {
  if (createForm.coverPreview) URL.revokeObjectURL(createForm.coverPreview)
  createForm.coverFile = null
  createForm.coverPreview = ''
  if (coverInput.value) coverInput.value.value = ''
}
function onCoverSelected(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  if (!file.type.startsWith('image/')) {
    alert('请选择图片文件（jpg/png/gif/webp）')
    target.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    alert('图片大小不能超过 5MB')
    target.value = ''
    return
  }
  if (createForm.coverPreview) URL.revokeObjectURL(createForm.coverPreview)
  createForm.coverFile = file
  createForm.coverPreview = URL.createObjectURL(file)
}
function clearCover() {
  if (createForm.coverPreview) URL.revokeObjectURL(createForm.coverPreview)
  createForm.coverFile = null
  createForm.coverPreview = ''
  if (coverInput.value) coverInput.value.value = ''
}
async function submitCreateProject() {
  const wsId = createForWsId.value
  const name = createForm.name.trim()
  if (wsId === null || !name) return
  creating.value = true
  try {
    let cover: string | undefined
    if (createForm.coverFile) {
      const { data } = await uploadCover(createForm.coverFile)
      cover = data.url
    }
    await createProject(name, wsId, {
      description: createForm.description.trim() || null,
      cover: cover ?? null,
    })
    showCreateModal.value = false
    resetCreateForm()
    createForWsId.value = null
    await loadProjects(wsId)
  } finally {
    creating.value = false
  }
}

function startEditProject(p: Project) {
  editingProjectId.value = p.id
  editingProjectName.value = p.name
}
async function saveEditProject(wsId: number) {
  const id = editingProjectId.value
  const name = editingProjectName.value.trim()
  if (id === null || !name) {
    editingProjectId.value = null
    return
  }
  try {
    await updateProject(id, name)
  } finally {
    editingProjectId.value = null
    await loadProjects(wsId)
  }
}
function cancelEditProject() {
  editingProjectId.value = null
}

async function handleDeleteProject(p: Project) {
  if (!confirm(`确定删除项目「${p.name}」吗？其下分组和待办都会被删除。`)) return
  await deleteProject(p.id)
  await loadProjects(p.workspace_id)
}

function openProject(p: Project) {
  router.push(`/projects/${p.id}`)
}

function handleLogout() {
  clearAuth()
  router.push('/login')
}

function onGlobalKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && showCreateModal.value) closeCreateModal()
}

onMounted(async () => {
  await fetchUser()
  await Promise.all([loadWorkspaces(), loadSharedProjects()])
  // 默认展开所有工作区，并预先加载其下项目
  for (const ws of workspaces.value) {
    expandedWs.value.add(ws.id)
  }
  await Promise.all(workspaces.value.map((ws) => loadProjects(ws.id)))
  window.addEventListener('keydown', onGlobalKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
})
</script>

<template>
  <div class="page">
    <header class="app-header">
      <h1>工作区</h1>
      <div class="user-info">
        <span v-if="authState.user">{{ authState.user.username }}</span>
        <button class="btn-link" @click="handleLogout">退出</button>
      </div>
    </header>

    <div class="toolbar">
      <span class="hint"
        >选择或创建一个工作区，在其下管理项目；点击项目进入待办看板，可在项目内邀请成员协作。默认工作区不可删除，删除其他工作区时其中的项目会自动迁入默认工作区。</span
      >
      <button class="btn-primary" @click="showAddWs = !showAddWs">
        {{ showAddWs ? '取消' : '+ 新建工作区' }}
      </button>
    </div>

    <div v-if="showAddWs" class="add-form">
      <input
        v-model="newWsName"
        type="text"
        placeholder="工作区名称"
        maxlength="100"
        @keyup.enter="handleAddWs"
      />
      <button class="btn-primary" :disabled="addingWs" @click="handleAddWs">
        {{ addingWs ? '添加中...' : '添加' }}
      </button>
    </div>

    <section v-if="sharedProjects.length" class="shared-section">
      <h2 class="section-title">
        共享给我的项目
        <span class="section-hint">别人邀请你协作，权限由对方分配</span>
      </h2>
      <div class="project-grid">
        <div
          v-for="p in sharedProjects"
          :key="p.id"
          class="project-card shared-card"
          @click="openProject(p)"
        >
          <div class="project-card-cover">
            <img :src="coverUrl(p)" :alt="p.name" />
          </div>
          <div class="project-card-title" :title="p.name">{{ p.name }}</div>
          <div v-if="p.description" class="project-card-desc" :title="p.description">
            {{ p.description }}
          </div>
          <div class="project-card-footer">
            <span class="role-tag" :class="`role-${p.role}`">{{ roleText(p.role) }}</span>
            <button class="btn-link enter-link" @click.stop="openProject(p)">进入 →</button>
          </div>
        </div>
      </div>
    </section>

    <div v-if="workspaces.length === 0 && !sharedProjects.length" class="empty">
      还没有工作区，点击右上角「新建工作区」开始吧。
    </div>

    <div class="ws-list">
      <div
        v-for="ws in workspaces"
        :key="ws.id"
        class="ws-card"
        :class="{
          'ws-dragging': dragWsId === ws.id,
          'ws-drag-over-before': dragOverWsId === ws.id && dragOverWsPos === 'before',
          'ws-drag-over-after': dragOverWsId === ws.id && dragOverWsPos === 'after',
        }"
        @dragover="onWsDragOver(ws, $event)"
        @drop="onWsDrop(ws, $event)"
      >
        <div
          class="ws-header"
          :draggable="editingWsId !== ws.id"
          @dragstart="onWsDragStart(ws, $event)"
          @dragend="onWsDragEnd"
        >
          <span class="drag-grip" title="按住拖动，调整工作区顺序">&#8942;&#8942;</span>
          <button class="collapse-btn" @click="toggleExpand(ws)">
            {{ isExpanded(ws.id) ? '▾' : '▸' }}
          </button>
          <template v-if="editingWsId === ws.id">
            <input
              v-model="editingWsName"
              class="name-input"
              type="text"
              maxlength="100"
              @keyup.enter="saveEditWs"
              @blur="saveEditWs"
            />
            <button class="btn-link" @click="cancelEditWs">取消</button>
          </template>
          <template v-else>
            <span class="ws-name" @click="toggleExpand(ws)">{{ ws.name }}</span>
            <span
              v-if="ws.is_default"
              class="default-tag"
              title="默认工作区不可删除；删除其他工作区时，其中的项目会自动迁入这里"
              >默认</span
            >
            <span v-if="loadedWs.has(ws.id)" class="count">
              {{ (projectsMap[ws.id] || []).length }} 个项目
            </span>
          </template>
          <div v-if="editingWsId !== ws.id" class="ws-actions">
            <button class="btn-icon" title="重命名" @click="startEditWs(ws)">&#9998;</button>
            <button
              v-if="!ws.is_default"
              class="btn-icon btn-danger"
              title="删除（其下项目会迁移到默认工作区）"
              @click="handleDeleteWs(ws)"
            >
              &#10005;
            </button>
          </div>
        </div>

        <div v-if="isExpanded(ws.id)" class="ws-body">
          <div class="project-grid">
            <div
              v-for="p in projectsMap[ws.id] || []"
              :key="p.id"
              class="project-card"
              @click="editingProjectId !== p.id && openProject(p)"
            >
              <template v-if="editingProjectId === p.id">
                <input
                  v-model="editingProjectName"
                  class="card-name-input"
                  type="text"
                  maxlength="100"
                  autofocus
                  @click.stop
                  @keyup.enter="saveEditProject(ws.id)"
                  @keyup.esc="cancelEditProject"
                  @blur="saveEditProject(ws.id)"
                />
                <div class="card-edit-actions" @click.stop>
                  <button class="btn-link" @click="saveEditProject(ws.id)">保存</button>
                  <button class="btn-link" @click="cancelEditProject">取消</button>
                </div>
              </template>
              <template v-else>
                <div class="project-card-cover">
                  <img v-if="coverUrl(p)" :src="coverUrl(p)" :alt="p.name" />
                  <span v-else class="project-card-icon">▣</span>
                </div>
                <div class="project-card-title" :title="p.name">{{ p.name }}</div>
                <div v-if="p.description" class="project-card-desc" :title="p.description">
                  {{ p.description }}
                </div>
                <div class="project-card-footer">
                  <button class="btn-link enter-link" @click.stop="openProject(p)">进入 →</button>
                  <span v-if="p.member_count > 1" class="member-count" :title="`${p.member_count} 人协作`">
                    {{ p.member_count }} 人
                  </span>
                  <div class="project-card-actions" @click.stop>
                    <button class="btn-icon" title="重命名" @click="startEditProject(p)">&#9998;</button>
                    <button class="btn-icon btn-danger" title="删除" @click="handleDeleteProject(p)">&#10005;</button>
                  </div>
                </div>
              </template>
            </div>

            <!-- 新建项目卡片，固定在最后 -->
            <div class="project-card add-project-card" @click="openCreateModal(ws.id)">
              <span class="add-plus">+</span>
              <span class="add-text">新建项目</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 创建项目弹窗 -->
    <div v-if="showCreateModal" class="modal-overlay" @click.self="closeCreateModal">
      <div class="modal" @click.stop>
        <h3>新建项目</h3>
        <div class="modal-body">
          <div class="modal-field">
            <label>项目名称 <span class="req">*</span></label>
            <input
              v-model="createForm.name"
              type="text"
              maxlength="100"
              placeholder="给项目起个名字"
              autofocus
              @keyup.enter="submitCreateProject"
            />
          </div>
          <div class="modal-field">
            <label>项目描述</label>
            <textarea
              v-model="createForm.description"
              maxlength="500"
              rows="3"
              placeholder="简要描述这个项目（可选）"
            ></textarea>
          </div>
          <div class="modal-field">
            <label>项目封面</label>
            <div v-if="createForm.coverPreview" class="cover-preview">
              <img :src="createForm.coverPreview" alt="封面预览" />
              <button class="btn-link cover-remove" @click="clearCover">移除</button>
            </div>
            <div v-else class="cover-upload-area" @click="coverInput?.click()">
              <span class="cover-upload-icon">▣</span>
              <span>点击选择封面图片</span>
              <span class="cover-upload-hint">支持 jpg / png / gif / webp，不超过 5MB</span>
            </div>
            <input
              ref="coverInput"
              type="file"
              accept="image/*"
              style="display: none"
              @change="onCoverSelected"
            />
          </div>
        </div>
        <div class="modal-actions">
          <button class="btn-secondary" :disabled="creating" @click="closeCreateModal">取消</button>
          <button
            class="btn-primary"
            :disabled="creating || !createForm.name.trim()"
            @click="submitCreateProject"
          >
            {{ creating ? '创建中...' : '创建' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  min-height: 100vh;
  padding: 1rem;
  background: #f4f5f7;
  box-sizing: border-box;
}
.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1rem;
}
.app-header h1 {
  font-size: 1.4rem;
  color: #2c3e50;
  margin: 0;
}
.user-info {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: #666;
}
.btn-link {
  background: none;
  border: none;
  color: #4a90d9;
  cursor: pointer;
  font-size: 0.85rem;
  padding: 0;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  margin-bottom: 0.75rem;
}
.hint {
  font-size: 0.8rem;
  color: #888;
}
.btn-primary {
  background: #4a90d9;
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 0.45rem 0.9rem;
  cursor: pointer;
  font-size: 0.85rem;
}
.btn-primary:hover:not(:disabled) {
  background: #357abd;
}
.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.btn-secondary {
  background: #fff;
  color: #4a90d9;
  border: 1px solid #d0d7de;
  border-radius: 6px;
  padding: 0.4rem 0.8rem;
  cursor: pointer;
  font-size: 0.8rem;
}
.btn-secondary:hover {
  background: #f0f6ff;
}
.btn-secondary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.add-form {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 1rem;
}
.add-form input,
.name-input {
  padding: 0.45rem 0.7rem;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  flex: 1;
  min-width: 120px;
}
.empty {
  text-align: center;
  color: #999;
  padding: 3rem 0;
}
.ws-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.ws-card {
  position: relative;
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
  overflow: hidden;
}
.ws-card.ws-dragging {
  opacity: 0.5;
}
.ws-card.ws-drag-over-before::before,
.ws-card.ws-drag-over-after::after {
  content: '';
  position: absolute;
  left: 0.4rem;
  right: 0.4rem;
  height: 3px;
  border-radius: 2px;
  background: #4a90d9;
  z-index: 2;
}
.ws-card.ws-drag-over-before::before {
  top: 0;
}
.ws-card.ws-drag-over-after::after {
  bottom: 0;
}
.drag-grip {
  color: #c6cfda;
  font-size: 0.7rem;
  line-height: 1;
  letter-spacing: -1px;
  cursor: grab;
  user-select: none;
}
.ws-header:active .drag-grip {
  cursor: grabbing;
}
.default-tag {
  font-size: 0.68rem;
  line-height: 1.6;
  color: #2f6fbf;
  background: #e8f0fe;
  border: 1px solid #d5e3fb;
  border-radius: 10px;
  padding: 0 0.4rem;
  white-space: nowrap;
  cursor: help;
}
.ws-header {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
}
.collapse-btn {
  background: none;
  border: none;
  cursor: pointer;
  color: #888;
  font-size: 0.8rem;
  padding: 0 0.2rem;
}
.ws-name {
  font-weight: 600;
  color: #2c3e50;
  cursor: pointer;
  font-size: 1rem;
}
.ws-name:hover {
  color: #4a90d9;
}
.count {
  font-size: 0.7rem;
  color: #6b7785;
  background: #eef0f3;
  border-radius: 10px;
  padding: 0.05rem 0.5rem;
}
.ws-actions {
  margin-left: auto;
  display: flex;
  gap: 0.25rem;
  opacity: 0;
  transition: opacity 0.15s;
}
.ws-header:hover .ws-actions {
  opacity: 1;
}
.btn-icon {
  background: none;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  padding: 0.2rem 0.4rem;
  font-size: 0.8rem;
  color: #888;
}
.btn-icon:hover {
  background: rgba(0, 0, 0, 0.08);
  color: #4a90d9;
}
.btn-danger:hover {
  background: rgba(231, 76, 60, 0.12);
  color: #e74c3c;
}
.ws-body {
  border-top: 1px solid #eef0f3;
  padding: 0.75rem 1rem;
  background: #fafbfc;
}
.project-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, 240px);
  gap: 1rem;
  justify-content: start;
}
.project-card {
  background: #fff;
  border: 1px solid #e6e8eb;
  border-radius: 10px;
  padding: 0.9rem;
  min-height: 210px;
  display: flex;
  flex-direction: column;
  cursor: pointer;
  transition: box-shadow 0.15s, border-color 0.15s, transform 0.08s;
  box-sizing: border-box;
}
.project-card:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  border-color: #c9d3df;
}
.project-card-cover {
  width: 100%;
  height: 120px;
  border-radius: 8px;
  overflow: hidden;
  background: #eaf2fb;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 0.6rem;
  flex: 0 0 auto;
}
.project-card-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.project-card-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.7);
  color: #4a90d9;
  font-size: 1.2rem;
  line-height: 1;
}
.project-card-title {
  font-weight: 600;
  color: #2c3e50;
  font-size: 0.95rem;
  line-height: 1.35;
  flex: 0 0 auto;
  word-break: break-all;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  cursor: pointer;
}
.project-card-title:hover {
  color: #4a90d9;
}
.project-card-desc {
  font-size: 0.78rem;
  color: #6b7785;
  line-height: 1.45;
  margin-top: 0.25rem;
  flex: 0 0 auto;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
}
.project-card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding-top: 0.5rem;
}
.enter-link {
  font-size: 0.8rem;
}
.project-card-actions {
  display: flex;
  gap: 0.15rem;
  opacity: 0;
  transition: opacity 0.15s;
}
.project-card:hover .project-card-actions {
  opacity: 1;
}
.add-project-card {
  justify-content: center;
  align-items: center;
  flex-direction: column;
  gap: 0.35rem;
  border: 1px dashed #c4ccd6;
  background: #fafbfc;
  color: #6b7785;
}
.add-project-card:hover {
  border-color: #4a90d9;
  color: #4a90d9;
  background: #f4f8fd;
}
.add-project-card.editing {
  cursor: default;
  align-items: stretch;
  justify-content: flex-start;
  gap: 0.5rem;
}
.add-plus {
  font-size: 1.5rem;
  line-height: 1;
  font-weight: 300;
}
.add-text {
  font-size: 0.85rem;
}
.card-name-input {
  width: 100%;
  padding: 0.4rem 0.55rem;
  border: 1px solid #4a90d9;
  border-radius: 6px;
  font-size: 0.9rem;
  box-sizing: border-box;
}
.card-edit-actions {
  display: flex;
  gap: 0.75rem;
  justify-content: flex-end;
}
.btn-link:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* ---- 共享项目 ---- */
.shared-section {
  margin-bottom: 1rem;
}
.section-title {
  display: flex;
  align-items: baseline;
  gap: 0.6rem;
  margin: 0 0 0.6rem;
  font-size: 0.95rem;
  color: #2c3e50;
}
.section-hint {
  font-size: 0.75rem;
  font-weight: 400;
  color: #9aa4b2;
}
.shared-card {
  background: #fcfdff;
  border-style: solid;
  border-color: #dbe7f5;
}
.role-tag {
  font-size: 0.7rem;
  padding: 0.1rem 0.45rem;
  border-radius: 10px;
  background: #eef2f7;
  color: #5b6774;
  white-space: nowrap;
}
.role-tag.role-owner {
  background: #e8f0fe;
  color: #2f6fbf;
}
.role-tag.role-admin {
  background: #fdf0e6;
  color: #b06a2b;
}
.role-tag.role-editor {
  background: #eaf6ee;
  color: #3d8455;
}
.role-tag.role-viewer {
  background: #f1f2f4;
  color: #6b7785;
}
.member-count {
  font-size: 0.72rem;
  color: #8a94a1;
  margin-left: auto;
  margin-right: 0.4rem;
}

/* ---- 创建项目弹窗 ---- */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}
.modal {
  background: #fff;
  border-radius: 12px;
  width: 440px;
  max-width: calc(100vw - 2rem);
  max-height: calc(100vh - 2rem);
  overflow: auto;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.2);
}
.modal h3 {
  margin: 0;
  padding: 1rem 1.25rem;
  font-size: 1.05rem;
  color: #2c3e50;
  border-bottom: 1px solid #eef0f3;
}
.modal-body {
  padding: 1rem 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}
.modal-field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}
.modal-field label {
  font-size: 0.82rem;
  color: #555;
  font-weight: 500;
}
.req {
  color: #e74c3c;
}
.modal-field input,
.modal-field textarea {
  padding: 0.5rem 0.65rem;
  border: 1px solid #d0d7de;
  border-radius: 6px;
  font-size: 0.88rem;
  font-family: inherit;
  box-sizing: border-box;
  width: 100%;
  resize: vertical;
}
.modal-field input:focus,
.modal-field textarea:focus {
  outline: none;
  border-color: #4a90d9;
}
.cover-upload-area {
  border: 1px dashed #c4ccd6;
  border-radius: 8px;
  padding: 1.2rem;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.3rem;
  cursor: pointer;
  color: #6b7785;
  background: #fafbfc;
}
.cover-upload-area:hover {
  border-color: #4a90d9;
  color: #4a90d9;
  background: #f4f8fd;
}
.cover-upload-icon {
  font-size: 1.4rem;
  line-height: 1;
}
.cover-upload-hint {
  font-size: 0.7rem;
  color: #9aa4b2;
}
.cover-preview {
  position: relative;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid #e6e8eb;
}
.cover-preview img {
  width: 100%;
  height: 140px;
  object-fit: cover;
  display: block;
}
.cover-remove {
  position: absolute;
  top: 0.4rem;
  right: 0.4rem;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  border-radius: 4px;
  padding: 0.15rem 0.5rem;
  font-size: 0.72rem;
}
.cover-remove:hover {
  background: rgba(0, 0, 0, 0.75);
  color: #fff;
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
  padding: 0.85rem 1.25rem;
  border-top: 1px solid #eef0f3;
  background: #fafbfc;
}
</style>
