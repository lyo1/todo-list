<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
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
  reorderProjects,
  uploadCover,
  listProjectMembers,
  addProjectMember,
  updateProjectMemberRole,
  removeProjectMember,
  ROLE_LABELS,
  type Project,
  type ProjectRole,
} from '../api/projects'
import { withBase } from '../api/client'
import { authState, clearAuth, displayName, fetchUser } from '../stores/auth'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import UserAvatar from '../components/UserAvatar.vue'
import MemberAvatarStack from '../components/MemberAvatarStack.vue'
import CountBadge from '../components/CountBadge.vue'
import ProfileDialog from '../components/ProfileDialog.vue'
import { useConfirm } from '../composables/useConfirm'

const router = useRouter()

// 我的昵称（昵称优先，兜底用户名）与资料弹窗
const myName = computed(() => displayName(authState.user))
const showProfile = ref(false)

// 卡片式确认弹窗（替代浏览器默认 confirm）
const { confirmState, askConfirm, answerConfirm } = useConfirm()

// ---- 数据 ----
const workspaces = ref<Workspace[]>([])
// 别人邀请我协作的项目
const sharedProjects = ref<Project[]>([])
const projectsMap = reactive<Record<number, Project[]>>({})
const loadedWs = ref<Set<number>>(new Set())

/** 改完昵称/头像后，把已加载工作区的项目卡预览一起刷新 */
async function refreshLoadedProjects() {
  await Promise.all(
    workspaces.value.filter((ws) => loadedWs.value.has(ws.id)).map((ws) => loadProjects(ws.id)),
  )
}
const expandedWs = ref<Set<number>>(new Set())

// ---- 工作区 ----
const showAddWs = ref(false)
const newWsName = ref('')
const addingWs = ref(false)
const editingWsId = ref<number | null>(null)
const editingWsName = ref('')

// ---- 项目弹窗（新建 / 编辑共用一套表单）----
type AssignableRole = Exclude<ProjectRole, 'owner'>

interface MemberDraft {
  user_id: number | null
  username: string
  email: string
  role: ProjectRole
  isOwner: boolean
  /** 编辑前的角色，保存时用来算差异；新加的成员为 null */
  originalRole: AssignableRole | null
}

const showProjectModal = ref(false)
const projectModalMode = ref<'create' | 'edit'>('create')
const projectModalWsId = ref<number | null>(null)
const editingProject = ref<Project | null>(null)
const projectSaving = ref(false)
const projectModalError = ref('')
const membersLoading = ref(false)
const projectForm = reactive({
  name: '',
  description: '',
  coverFile: null as File | null,
  coverPreview: '',
  coverKept: null as string | null,
})
const coverInput = ref<HTMLInputElement | null>(null)
const projectMembers = ref<MemberDraft[]>([])
const originalMembers = ref<{ user_id: number; role: AssignableRole }[]>([])
const memberDraft = reactive<{ username: string; role: AssignableRole }>({
  username: '',
  role: 'editor',
})

const ROLE_OPTIONS: { value: AssignableRole; label: string }[] = [
  { value: 'viewer', label: '只读' },
  { value: 'editor', label: '读写' },
  { value: 'admin', label: '管理员' },
]

/** 只有所有者可以直接授予管理员权限 */
const canGrantAdmin = computed(
  () => projectModalMode.value === 'create' || editingProject.value?.role === 'owner',
)
const roleOptions = computed(() =>
  ROLE_OPTIONS.filter((o) => o.value !== 'admin' || canGrantAdmin.value),
)
const modalCoverSrc = computed(() => {
  if (projectForm.coverPreview) return projectForm.coverPreview
  if (projectForm.coverKept) return withBase(projectForm.coverKept)
  return ''
})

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
  if (ws.is_default) return // 默认工作区不允许改名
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
  const ok = await askConfirm({
    title: '删除工作区',
    message: `确定删除工作区「${ws.name}」吗？`,
    detail: moveTip,
    confirmText: '删除工作区',
  })
  if (!ok) return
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
  if (dragProjectId.value !== null) {
    onWsProjectsDragOver(ws, e)
    return
  }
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
  if (dragProjectId.value !== null) {
    onWsProjectsDrop(ws, e)
    return
  }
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

// ---- 项目拖拽：工作区内排序 + 拖到另一个工作区换归属 ----
const dragProjectId = ref<number | null>(null)
const dragOverProjectId = ref<number | null>(null)
const dragOverProjectPos = ref<'before' | 'after' | null>(null)
const dragOverWsForProject = ref<number | null>(null)
let projectReorderGen = 0

/** 只有项目所有者/管理员能把它挪来挪去，只读、读写成员只能看 */
function canDragProject(p: Project) {
  return p.role === 'owner' || p.role === 'admin'
}

function clearProjectDragState() {
  dragProjectId.value = null
  dragOverProjectId.value = null
  dragOverProjectPos.value = null
  dragOverWsForProject.value = null
}

function findProject(id: number): Project | null {
  for (const list of Object.values(projectsMap)) {
    const hit = list.find((p) => p.id === id)
    if (hit) return hit
  }
  return null
}

function onProjectDragStart(p: Project, e: DragEvent) {
  if (!canDragProject(p)) {
    e.preventDefault()
    return
  }
  dragProjectId.value = p.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(p.id))
  }
}

function onProjectDragOver(p: Project, wsId: number, e: DragEvent) {
  if (dragProjectId.value === null) return
  e.preventDefault()
  e.stopPropagation()
  dragOverWsForProject.value = wsId
  if (p.id === dragProjectId.value) {
    dragOverProjectId.value = null
    dragOverProjectPos.value = null
    return
  }
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  dragOverProjectId.value = p.id
  dragOverProjectPos.value = e.clientX < rect.left + rect.width / 2 ? 'before' : 'after'
}

function onProjectDrop(p: Project, wsId: number, e: DragEvent) {
  if (dragProjectId.value === null) return
  e.preventDefault()
  e.stopPropagation()
  const fromId = dragProjectId.value
  const pos = dragOverProjectPos.value
  clearProjectDragState()
  if (fromId === p.id) return
  void moveProjectTo(fromId, wsId, p.id, pos === 'before' ? 'before' : 'after')
}

/** 拖到工作区的空白处 / 标题栏：插到该工作区末尾 */
function onWsProjectsDragOver(ws: Workspace, e: DragEvent) {
  if (dragProjectId.value === null) return
  e.preventDefault()
  dragOverWsForProject.value = ws.id
}

function onWsProjectsDrop(ws: Workspace, e: DragEvent) {
  if (dragProjectId.value === null) return
  e.preventDefault()
  const fromId = dragProjectId.value
  clearProjectDragState()
  void moveProjectTo(fromId, ws.id, null, 'end')
}

async function moveProjectTo(
  fromId: number,
  targetWsId: number,
  targetProjectId: number | null,
  pos: 'before' | 'after' | 'end',
) {
  const moving = findProject(fromId)
  if (!moving) return
  if (!loadedWs.value.has(targetWsId)) await loadProjects(targetWsId)

  const sourceWsId = moving.workspace_id
  const targetList = (projectsMap[targetWsId] || []).filter((p) => p.id !== fromId)

  let insertAt = targetList.length
  if (targetProjectId !== null) {
    const idx = targetList.findIndex((p) => p.id === targetProjectId)
    if (idx === -1) return
    insertAt = pos === 'before' ? idx : idx + 1
  }

  const nextTarget: Project[] = [
    ...targetList.slice(0, insertAt),
    { ...moving, workspace_id: targetWsId },
    ...targetList.slice(insertAt),
  ]

  await persistProjectMove(fromId, sourceWsId, targetWsId, nextTarget)
}

async function persistProjectMove(
  movedId: number,
  sourceWsId: number,
  targetWsId: number,
  nextTarget: Project[],
) {
  const gen = ++projectReorderGen
  const prevTarget = projectsMap[targetWsId] || []
  const prevSource = projectsMap[sourceWsId] || []
  const crossWorkspace = sourceWsId !== targetWsId

  // 乐观更新：目标工作区换成新顺序，跨工作区时同时从源工作区移除
  projectsMap[targetWsId] = nextTarget
  if (crossWorkspace) {
    projectsMap[sourceWsId] = prevSource.filter((p) => p.id !== movedId)
    expandedWs.value.add(targetWsId)
  }

  try {
    const { data } = await reorderProjects(nextTarget.map((p) => p.id), targetWsId)
    if (gen !== projectReorderGen) return
    projectsMap[targetWsId] = data
    if (crossWorkspace) await loadProjects(sourceWsId)
  } catch {
    if (gen !== projectReorderGen) return
    projectsMap[targetWsId] = prevTarget
    projectsMap[sourceWsId] = prevSource
    if (crossWorkspace) await loadProjects(sourceWsId)
  }
}

// ---- 项目 CRUD ----
function openCreateProjectModal(wsId: number) {
  projectModalMode.value = 'create'
  projectModalWsId.value = wsId
  editingProject.value = null
  projectMembers.value = []
  originalMembers.value = []
  memberDraft.username = ''
  memberDraft.role = 'editor'
  resetProjectForm()
  showProjectModal.value = true
}

async function openEditProjectModal(p: Project) {
  projectModalMode.value = 'edit'
  projectModalWsId.value = p.workspace_id
  editingProject.value = p
  projectMembers.value = []
  originalMembers.value = []
  memberDraft.username = ''
  memberDraft.role = 'editor'
  resetProjectForm()
  projectForm.name = p.name
  projectForm.description = p.description ?? ''
  projectForm.coverKept = p.cover
  showProjectModal.value = true
  membersLoading.value = true
  try {
    const { data } = await listProjectMembers(p.id)
    projectMembers.value = data.map((m) => ({
      user_id: m.user_id,
      username: m.username,
      email: m.email,
      role: m.role,
      isOwner: m.is_owner || m.role === 'owner',
      originalRole: m.role === 'owner' ? null : (m.role as AssignableRole),
    }))
    originalMembers.value = projectMembers.value
      .filter((m) => !m.isOwner && m.user_id !== null)
      .map((m) => ({ user_id: m.user_id as number, role: m.role as AssignableRole }))
  } catch {
    projectModalError.value = '成员列表加载失败，稍后重试即可'
  } finally {
    membersLoading.value = false
  }
}

function closeProjectModal(force = false) {
  if (projectSaving.value && !force) return
  resetProjectForm()
  projectMembers.value = []
  originalMembers.value = []
  editingProject.value = null
  showProjectModal.value = false
}

function resetProjectForm() {
  if (projectForm.coverPreview) URL.revokeObjectURL(projectForm.coverPreview)
  projectForm.name = ''
  projectForm.description = ''
  projectForm.coverFile = null
  projectForm.coverPreview = ''
  projectForm.coverKept = null
  projectModalError.value = ''
  if (coverInput.value) coverInput.value.value = ''
}

function onCoverSelected(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  if (!file.type.startsWith('image/')) {
    projectModalError.value = '请选择图片文件（jpg/png/gif/webp）'
    target.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    projectModalError.value = '图片大小不能超过 5MB'
    target.value = ''
    return
  }
  if (projectForm.coverPreview) URL.revokeObjectURL(projectForm.coverPreview)
  projectForm.coverFile = file
  projectForm.coverPreview = URL.createObjectURL(file)
  projectModalError.value = ''
}

function clearCover() {
  if (projectForm.coverPreview) URL.revokeObjectURL(projectForm.coverPreview)
  projectForm.coverFile = null
  projectForm.coverPreview = ''
  projectForm.coverKept = null
  if (coverInput.value) coverInput.value.value = ''
}

/** 把「添加参与人员」输入框里的人加进列表 */
function attachMember() {
  const username = memberDraft.username.trim()
  if (!username) return
  projectModalError.value = ''
  const lower = username.toLowerCase()
  const dup = projectMembers.value.some(
    (m) => m.username.toLowerCase() === lower || (m.email && m.email.toLowerCase() === lower),
  )
  if (dup) {
    projectModalError.value = `「${username}」已在列表里`
    return
  }
  if (authState.user && authState.user.username.toLowerCase() === lower) {
    projectModalError.value = '你自己就是项目所有者，不用再添加'
    return
  }
  projectMembers.value.push({
    user_id: null,
    username,
    email: '',
    role: memberDraft.role,
    isOwner: false,
    originalRole: null,
  })
  memberDraft.username = ''
}

function removeDraftMember(index: number) {
  projectMembers.value.splice(index, 1)
  projectModalError.value = ''
}

function apiErrorMessage(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: string[] }
    if (first?.msg) return first.msg
  }
  return fallback
}

/** 编辑时按差异同步成员：先移除、再改角色、最后加新人 */
async function syncProjectMembers(projectId: number) {
  const current = projectMembers.value.filter((m) => !m.isOwner)
  const keptIds = new Set(
    current.map((m) => m.user_id).filter((id): id is number => id !== null),
  )
  for (const orig of originalMembers.value) {
    if (!keptIds.has(orig.user_id)) {
      await removeProjectMember(projectId, orig.user_id)
    }
  }
  for (const m of current) {
    if (m.user_id === null) {
      await addProjectMember(projectId, m.username, m.role as AssignableRole)
      continue
    }
    const orig = originalMembers.value.find((o) => o.user_id === m.user_id)
    if (orig && orig.role !== m.role) {
      await updateProjectMemberRole(projectId, m.user_id, m.role as AssignableRole)
    }
  }
}

async function submitProjectModal() {
  const name = projectForm.name.trim()
  if (!name) {
    projectModalError.value = '请填写项目名称'
    return
  }
  projectSaving.value = true
  projectModalError.value = ''
  try {
    let cover: string | null | undefined
    if (projectForm.coverFile) {
      const { data } = await uploadCover(projectForm.coverFile)
      cover = data.url
    } else if (projectModalMode.value === 'edit' && !projectForm.coverKept) {
      cover = null // 明确把原有封面移除
    }
    const description = projectForm.description.trim() || null

    if (projectModalMode.value === 'create') {
      const wsId = projectModalWsId.value
      if (wsId === null) return
      const members = projectMembers.value
        .filter((m) => !m.isOwner)
        .map((m) => ({ username: m.username, role: m.role as AssignableRole }))
      const { data } = await createProject(name, wsId, {
        description,
        cover: cover ?? null,
        members,
      })
      closeProjectModal(true)
      expandedWs.value.add(wsId)
      await loadProjects(wsId)
      expandedWs.value.add(data.workspace_id)
      return
    }

    const project = editingProject.value
    if (!project) return
    const wsId = project.workspace_id
    try {
      await updateProject(project.id, name, { description, cover })
      await syncProjectMembers(project.id)
    } catch (err) {
      projectModalError.value = `项目信息已保存，但参与人员调整失败：${apiErrorMessage(err, '请重试')}`
      await loadProjects(wsId)
      return
    }
    closeProjectModal(true)
    await loadProjects(wsId)
  } catch (err) {
    projectModalError.value = apiErrorMessage(err, '保存失败，请稍后重试')
  } finally {
    projectSaving.value = false
  }
}

/** 编辑按钮只对有管理权限的人显示 */
function canManageProject(p: Project) {
  return p.role === 'owner' || p.role === 'admin'
}

async function handleDeleteProject(p: Project) {
  const ok = await askConfirm({
    title: '删除项目',
    message: `确定删除项目「${p.name}」吗？`,
    detail: '其下的分组和待办会一并删除，且无法恢复。',
    confirmText: '删除项目',
  })
  if (!ok) return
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
  if (e.key === 'Escape' && showProjectModal.value) closeProjectModal()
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
        <button
          type="button"
          class="user-me"
          title="编辑我的昵称和头像"
          @click="showProfile = true"
        >
          <UserAvatar
            :name="myName"
            :src="authState.user?.avatar_url"
            :user-id="authState.user?.id"
            :size="28"
            :ring="false"
          />
          <span class="user-me-name">{{ myName }}</span>
        </button>
        <button class="btn-link" @click="handleLogout">退出</button>
      </div>
    </header>

    <ProfileDialog
      :open="showProfile"
      :user="authState.user"
      @close="showProfile = false"
      @saved="refreshLoadedProjects"
    />

    <div class="toolbar">
      <span class="hint"
        >选择或创建一个工作区，在其下管理项目；点击项目进入待办看板，可在项目内邀请成员协作。默认工作区不可删除，删除其他工作区时其中的项目会自动迁入默认工作区；工作区和项目都支持拖拽排序，项目拖到别的工作区即改变归属。</span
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
          <div class="project-card-meta">
            <MemberAvatarStack
              v-if="p.member_preview && p.member_preview.length"
              :members="p.member_preview"
              :current-user-id="authState.user?.id"
              :size="22"
              :max-count="4"
              :interactive="false"
              :total-count="p.member_count"
            />
            <CountBadge :total="p.todo_total" :pending="p.todo_pending" size="sm" />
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
          'ws-drop-target': dragProjectId !== null && dragOverWsForProject === ws.id,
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
              title="默认工作区不可重命名、不可删除；删除其他工作区时，其中的项目会自动迁入这里"
              >默认</span
            >
            <span v-if="loadedWs.has(ws.id)" class="count">
              {{ (projectsMap[ws.id] || []).length }} 个项目
            </span>
          </template>
          <div v-if="editingWsId !== ws.id" class="ws-actions">
            <button
              v-if="!ws.is_default"
              class="btn-icon"
              title="重命名"
              @click="startEditWs(ws)"
            >
              &#9998;
            </button>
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
              :class="{
                'card-dragging': dragProjectId === p.id,
                'drag-over-before': dragOverProjectId === p.id && dragOverProjectPos === 'before',
                'drag-over-after': dragOverProjectId === p.id && dragOverProjectPos === 'after',
              }"
              :draggable="canDragProject(p)"
              :title="canDragProject(p) ? '按住拖动可调整顺序，拖到别的工作区即改变归属' : undefined"
              @dragstart="onProjectDragStart(p, $event)"
              @dragover="onProjectDragOver(p, ws.id, $event)"
              @drop="onProjectDrop(p, ws.id, $event)"
              @dragend="clearProjectDragState"
              @click="openProject(p)"
            >
              <div class="project-card-cover">
                <img v-if="coverUrl(p)" :src="coverUrl(p)" :alt="p.name" />
                <span v-else class="project-card-icon">▣</span>
              </div>
              <div class="project-card-title" :title="p.name">{{ p.name }}</div>
              <div v-if="p.description" class="project-card-desc" :title="p.description">
                {{ p.description }}
              </div>
              <div class="project-card-meta">
                <MemberAvatarStack
                  v-if="p.member_preview && p.member_preview.length"
                  :members="p.member_preview"
                  :current-user-id="authState.user?.id"
                  :size="22"
                  :max-count="4"
                  :interactive="false"
                  :total-count="p.member_count"
                />
                <CountBadge :total="p.todo_total" :pending="p.todo_pending" size="sm" />
              </div>
              <div class="project-card-footer">
                <button class="btn-link enter-link" @click.stop="openProject(p)">进入 →</button>
                <div class="project-card-actions" @click.stop>
                  <button
                    v-if="canManageProject(p)"
                    class="btn-icon"
                    title="编辑项目"
                    @click="openEditProjectModal(p)"
                  >
                    &#9998;
                  </button>
                  <button class="btn-icon btn-danger" title="删除" @click="handleDeleteProject(p)">&#10005;</button>
                </div>
              </div>
            </div>

            <!-- 新建项目卡片，固定在最后 -->
            <div class="project-card add-project-card" @click="openCreateProjectModal(ws.id)">
              <span class="add-plus">+</span>
              <span class="add-text">新建项目</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 项目弹窗：新建 / 编辑共用 -->
    <div v-if="showProjectModal" class="modal-overlay" @click.self="closeProjectModal()">
      <div class="modal" @click.stop>
        <h3>{{ projectModalMode === 'create' ? '新建项目' : '编辑项目' }}</h3>
        <div class="modal-body">
          <div class="modal-field">
            <label>项目名称 <span class="req">*</span></label>
            <input
              v-model="projectForm.name"
              type="text"
              maxlength="100"
              placeholder="给项目起个名字"
              autofocus
            />
          </div>
          <div class="modal-field">
            <label>项目描述</label>
            <textarea
              v-model="projectForm.description"
              maxlength="500"
              rows="3"
              placeholder="简要描述这个项目（可选）"
            ></textarea>
          </div>
          <div class="modal-field">
            <label>项目封面</label>
            <div v-if="modalCoverSrc" class="cover-preview">
              <img :src="modalCoverSrc" alt="封面预览" />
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
            <button
              v-if="modalCoverSrc"
              class="btn-link cover-replace-link"
              @click="coverInput?.click()"
            >
              更换封面
            </button>
          </div>

          <div class="modal-field">
            <label>参与人员</label>
            <div class="member-input-row">
              <input
                v-model="memberDraft.username"
                type="text"
                maxlength="100"
                placeholder="对方的用户名或注册邮箱"
                @keyup.enter.prevent="attachMember"
              />
              <select v-model="memberDraft.role" class="member-role-select">
                <option v-for="opt in roleOptions" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </select>
              <button
                class="btn-secondary member-add-btn"
                type="button"
                :disabled="!memberDraft.username.trim()"
                @click="attachMember"
              >
                添加
              </button>
            </div>
            <p class="modal-hint">
              对方需要先注册过账号；创建者自动是所有者，添加的人可随时在项目里调整
            </p>
            <p v-if="membersLoading" class="modal-hint">成员加载中…</p>
            <ul v-else class="member-list">
              <li v-if="projectModalMode === 'create'" class="member-row">
                <span class="member-name">
                  {{ authState.user?.username || '我' }}
                  <span class="member-email">我自己</span>
                </span>
                <span class="role-tag role-owner">所有者</span>
              </li>
              <li v-for="(m, i) in projectMembers" :key="m.user_id ?? `new-${i}`" class="member-row">
                <span class="member-name">
                  {{ m.username }}
                  <span v-if="m.email && m.email !== m.username" class="member-email">{{ m.email }}</span>
                </span>
                <span v-if="m.isOwner" class="role-tag role-owner">所有者</span>
                <template v-else>
                  <select v-model="m.role" class="member-role-select">
                    <option v-for="opt in roleOptions" :key="opt.value" :value="opt.value">
                      {{ opt.label }}
                    </option>
                  </select>
                  <button class="member-remove" type="button" title="移除" @click="removeDraftMember(i)">
                    &#10005;
                  </button>
                </template>
              </li>
            </ul>
          </div>

          <p v-if="projectModalError" class="modal-error">{{ projectModalError }}</p>
        </div>
        <div class="modal-actions">
          <button class="btn-secondary" :disabled="projectSaving" @click="closeProjectModal()">取消</button>
          <button
            class="btn-primary"
            :disabled="projectSaving || !projectForm.name.trim()"
            @click="submitProjectModal"
          >
            {{
              projectSaving
                ? '保存中...'
                : projectModalMode === 'create'
                  ? '创建项目'
                  : '保存修改'
            }}
          </button>
        </div>
      </div>
    </div>

    <ConfirmDialog
      :open="confirmState.open"
      :title="confirmState.title"
      :message="confirmState.message"
      :detail="confirmState.detail"
      :confirm-text="confirmState.confirmText"
      :cancel-text="confirmState.cancelText"
      :tone="confirmState.tone"
      @confirm="answerConfirm(true)"
      @cancel="answerConfirm(false)"
    />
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
  flex-wrap: wrap;
  gap: 0.5rem;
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
.user-me {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  border: 0;
  background: none;
  padding: 0.1rem 0.2rem;
  border-radius: 999px;
  cursor: pointer;
  color: #4a5568;
  font-size: 0.85rem;
  max-width: 160px;
}
.user-me:hover {
  background: #eef2f7;
}
.user-me-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
.ws-card.ws-drop-target {
  box-shadow: 0 0 0 2px #4a90d9, 0 1px 3px rgba(0, 0, 0, 0.08);
}
.ws-card.ws-drop-target .ws-body {
  background: #f2f7fd;
}
.project-card {
  position: relative;
}
.project-card.card-dragging {
  opacity: 0.45;
}
.project-card.drag-over-before::before,
.project-card.drag-over-after::after {
  content: '';
  position: absolute;
  top: 0.4rem;
  bottom: 0.4rem;
  width: 3px;
  border-radius: 2px;
  background: #4a90d9;
  z-index: 2;
}
.project-card.drag-over-before::before {
  left: -7px;
}
.project-card.drag-over-after::after {
  right: -7px;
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
.project-card-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  margin-top: auto;
  padding-top: 0.55rem;
  min-width: 0;
}
.project-card-meta .count-badge {
  margin-left: auto;
}
.project-card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 0.35rem;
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
.cover-replace-link {
  align-self: flex-start;
  padding: 0;
  font-size: 0.78rem;
  color: #4a90d9;
}
.member-input-row {
  display: flex;
  gap: 0.4rem;
  align-items: center;
}
.member-input-row input {
  flex: 1 1 auto;
  min-width: 0;
}
.member-role-select {
  border: 1px solid #d0d7de;
  border-radius: 6px;
  background: #fff;
  color: #3b4753;
  font-size: 0.8rem;
  font-family: inherit;
  padding: 0.4rem 0.25rem;
}
.member-add-btn {
  white-space: nowrap;
  padding: 0.42rem 0.7rem;
  font-size: 0.8rem;
}
.modal-hint {
  margin: 0;
  font-size: 0.72rem;
  color: #9aa4b2;
  line-height: 1.45;
}
.member-list {
  list-style: none;
  margin: 0.1rem 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  max-height: 170px;
  overflow-y: auto;
}
.member-row {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.35rem 0.5rem;
  border: 1px solid #eef0f3;
  border-radius: 6px;
  background: #fafbfc;
}
.member-name {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  font-size: 0.82rem;
  color: #2c3e50;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.member-email {
  font-size: 0.7rem;
  color: #9aa4b2;
}
.member-remove {
  background: none;
  border: none;
  color: #c0392b;
  font-size: 0.75rem;
  cursor: pointer;
  padding: 0.1rem 0.25rem;
  opacity: 0.65;
}
.member-remove:hover {
  opacity: 1;
}
.modal-error {
  margin: 0;
  font-size: 0.78rem;
  color: #c0392b;
  background: #fdf0ef;
  border: 1px solid #f5d5d2;
  border-radius: 6px;
  padding: 0.45rem 0.6rem;
  line-height: 1.45;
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
