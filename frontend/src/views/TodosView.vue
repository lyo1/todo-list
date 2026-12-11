<script setup lang="ts">
import { ref, reactive, onMounted, onBeforeUnmount, computed, watch, nextTick } from 'vue'
import {
  listTodos,
  createTodo,
  updateTodo,
  deleteTodo,
  reorderTodos,
  type Todo,
  type TodoCreate,
  type ListParams,
} from '../api/todos'
import {
  listGroups,
  createGroup,
  updateGroup,
  deleteGroup,
  reorderGroups,
  type Group,
} from '../api/groups'
import {
  getProject,
  getProjectStats,
  updateProject,
  listProjectMembers,
  addProjectMember,
  updateProjectMemberRole,
  removeProjectMember,
  transferProject,
  ROLE_LABELS,
  type GroupTaskStats,
  type ProjectMember,
  type ProjectRole,
  type ProjectStats,
} from '../api/projects'
import { authState, clearAuth, displayName, fetchUser } from '../stores/auth'
import { useRouter, useRoute } from 'vue-router'
import TodoItem from '../components/TodoItem.vue'
import TodoColorPicker from '../components/TodoColorPicker.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import UserAvatar from '../components/UserAvatar.vue'
import MemberAvatarStack from '../components/MemberAvatarStack.vue'
import ProfileDialog from '../components/ProfileDialog.vue'
import CountBadge from '../components/CountBadge.vue'
import { useConfirm } from '../composables/useConfirm'

const router = useRouter()
const route = useRoute()

// 卡片式确认弹窗（替代浏览器默认 confirm）
const { confirmState, askConfirm, answerConfirm } = useConfirm()

// ---- 当前项目上下文 ----
const projectId = computed(() => {
  const raw = route.params.projectId
  const n = Array.isArray(raw) ? Number(raw[0]) : Number(raw)
  return Number.isInteger(n) && n > 0 ? n : null
})
const projectName = ref('')
const projectDescription = ref<string | null>(null)
const projectError = ref(false)

// ---- 协作与权限 ----
const projectRole = ref<ProjectRole | null>(null)
const memberCount = ref(0)
const members = ref<ProjectMember[]>([])
const showMembers = ref(false)
const memberError = ref('')
const addingMember = ref(false)
const memberBusy = ref(false)
const addMemberForm = reactive({
  username: '',
  role: 'editor' as Exclude<ProjectRole, 'owner'>,
})

const myUserId = computed(() => authState.user?.id ?? null)
/** 头部展示的我的昵称（昵称优先，兜底用户名） */
const myName = computed(() => displayName(authState.user))
const showProfile = ref(false)

// 任务统计走服务端聚合，不受筛选与分页影响
const projectStats = ref<ProjectStats>({ total: 0, pending: 0, completed: 0, groups: [] })
const groupStatsMap = computed(() => {
  const map = new Map<number | null, GroupTaskStats>()
  for (const item of projectStats.value.groups) map.set(item.group_id, item)
  return map
})
function groupStatsOf(groupId: number | null): GroupTaskStats {
  return groupStatsMap.value.get(groupId) ?? { group_id: groupId, total: 0, pending: 0 }
}
/** 能编辑内容：读写 / 管理员 / 所有者 */
const canEdit = computed(
  () => projectRole.value === 'editor' || projectRole.value === 'admin' || projectRole.value === 'owner',
)
/** 能管理成员与删除他人内容：管理员 / 所有者 */
const canManage = computed(
  () => projectRole.value === 'admin' || projectRole.value === 'owner',
)
const isOwner = computed(() => projectRole.value === 'owner')

/** 管理员可授予/修改任意角色；管理员只能调整只读与读写 */
const assignableRoles = computed<Exclude<ProjectRole, 'owner'>[]>(() =>
  isOwner.value ? ['viewer', 'editor', 'admin'] : ['viewer', 'editor'],
)

function roleText(role: ProjectRole | null): string {
  return role ? ROLE_LABELS[role] : ''
}

/** editor 只能删自己创建的待办，admin 及以上可删任意 */
function canDeleteTodo(todo: Todo): boolean {
  if (canManage.value) return true
  return canEdit.value && todo.owner_id === myUserId.value
}

// ---- 数据 ----
const todos = ref<Todo[]>([])
const groups = ref<Group[]>([])
const loading = ref(false)

const filterCompleted = ref<string>('all')
const filterPriority = ref<string>('all')

// ---- 新建待办（弹窗） ----
const showAddModal = ref(false)
const newTitle = ref('')
const newDescription = ref('')
const newPriority = ref(1)
const newGroupId = ref<number | null>(null)
const newColor = ref<string | null>(null)
const adding = ref(false)
const addTitleInput = ref<HTMLInputElement | null>(null)

const priorityLabels = ['', 'P1', 'P2', 'P3', 'P4', 'P5']
const priorityColors = ['', '#e74c3c', '#e67e22', '#f1c40f', '#3498db', '#95a5a6']

// ---- 编辑待办 ----
const editingTodo = ref<Todo | null>(null)
const editTitle = ref('')
const editDescription = ref('')
const editPriority = ref(1)
const editGroupId = ref<number | null>(null)
const editColor = ref<string | null>(null)

// ---- 分组管理 ----
const showAddGroup = ref(false)
const newGroupName = ref('')
const addingGroup = ref(false)
const editingGroupKey = ref<string | null>(null)
const editingGroupName = ref('')

// ---- 折叠 ----
const collapsed = ref<Set<string>>(new Set())

function toggleCollapse(key: string) {
  if (collapsed.value.has(key)) collapsed.value.delete(key)
  else collapsed.value.add(key)
}
function isCollapsed(key: string) {
  return collapsed.value.has(key)
}

// ---- 统计 ----
const stats = computed(() => {
  const total = projectStats.value.total
  const pending = projectStats.value.pending
  return { total, done: total - pending, pending }
})

// 仅在未筛选时允许待办拖拽排序，避免只重排可见子集而打乱被隐藏项的顺序
const canReorder = computed(
  () => canEdit.value && filterCompleted.value === 'all' && filterPriority.value === 'all',
)

// 应用筛选后的待办
const filteredTodos = computed(() => {
  let list = todos.value
  if (filterCompleted.value !== 'all')
    list = list.filter((t) => String(t.completed) === filterCompleted.value)
  if (filterPriority.value !== 'all')
    list = list.filter((t) => String(t.priority) === filterPriority.value)
  return list
})

interface GroupSection {
  key: string
  groupId: number | null
  name: string
  isUngrouped: boolean
  todos: Todo[]
}

// 按分组组织：「未分组」固定在最左侧，其后是真实分组（按 sort_order）
const groupedSections = computed<GroupSection[]>(() => {
  const ungrouped: GroupSection = {
    key: 'ungrouped',
    groupId: null,
    name: '未分组',
    isUngrouped: true,
    todos: filteredTodos.value
      .filter((t) => t.group_id === null)
      .sort((a, b) => a.sort_order - b.sort_order),
  }
  const groupSections: GroupSection[] = groups.value
    .slice()
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((g) => ({
      key: String(g.id),
      groupId: g.id,
      name: g.name,
      isUngrouped: false,
      todos: filteredTodos.value
        .filter((t) => t.group_id === g.id)
        .sort((a, b) => a.sort_order - b.sort_order),
    }))
  return [ungrouped, ...groupSections]
})

// ---- 加载 ----
async function loadProject() {
  if (projectId.value === null) {
    projectError.value = true
    projectName.value = ''
    return
  }
  try {
    const { data } = await getProject(projectId.value)
    projectName.value = data.name
    projectDescription.value = data.description
    projectRole.value = data.role
    memberCount.value = data.member_count
    projectError.value = false
  } catch {
    projectError.value = true
    projectName.value = ''
  }
}

async function load(showLoading = true) {
  if (projectId.value === null) return
  if (showLoading) loading.value = true
  try {
    const pid = projectId.value
    const params: ListParams = { project_id: pid, limit: 100 }
    if (filterCompleted.value !== 'all')
      params.completed = filterCompleted.value === 'true'
    if (filterPriority.value !== 'all')
      params.priority = Number(filterPriority.value)
    const [g, t, s] = await Promise.all([
      listGroups(pid),
      listTodos(params),
      getProjectStats(pid).catch(() => null),
    ])
    groups.value = g.data
    todos.value = t.data
    if (s) projectStats.value = s.data
  } finally {
    if (showLoading) loading.value = false
  }
}

// ---- 待办 CRUD ----
function groupLabel(id: number | null) {
  if (id === null) return '未分组'
  return groups.value.find((g) => g.id === id)?.name ?? '未分组'
}

async function openAddModal(groupId: number | null) {
  newTitle.value = ''
  newDescription.value = ''
  newPriority.value = 1
  newColor.value = null
  newGroupId.value = groupId
  showAddModal.value = true
  await nextTick()
  addTitleInput.value?.focus()
}

function closeAddModal() {
  showAddModal.value = false
}

async function handleAdd() {
  if (!canEdit.value) return
  if (!newTitle.value.trim()) return
  adding.value = true
  try {
    const payload: TodoCreate = {
      title: newTitle.value.trim(),
      priority: newPriority.value,
      group_id: newGroupId.value,
      project_id: projectId.value as number,
    }
    if (newDescription.value.trim()) {
      payload.description = newDescription.value.trim()
    }
    if (newColor.value) {
      payload.color = newColor.value
    }
    await createTodo(payload)
    closeAddModal()
    await load(false)
  } finally {
    adding.value = false
  }
}

async function handleToggle(todo: Todo) {
  if (!canEdit.value) return
  await updateTodo(todo.id, { completed: !todo.completed })
  await load(false)
}

async function handleDelete(todo: Todo) {
  if (!canDeleteTodo(todo)) return
  const ok = await askConfirm({
    title: '删除待办',
    message: `「${todo.title}」删除后无法恢复。`,
    confirmText: '删除',
  })
  if (!ok) return
  await deleteTodo(todo.id)
  await load(false)
}

function startEdit(todo: Todo) {
  if (!canEdit.value) return
  editingTodo.value = todo
  editTitle.value = todo.title
  editDescription.value = todo.description || ''
  editPriority.value = todo.priority
  editGroupId.value = todo.group_id
  editColor.value = todo.color
}

async function handleEditSave() {
  if (!editingTodo.value || !editTitle.value.trim()) return
  await updateTodo(editingTodo.value.id, {
    title: editTitle.value.trim(),
    description: editDescription.value.trim() || null,
    priority: editPriority.value,
    group_id: editGroupId.value,
    color: editColor.value,
  })
  editingTodo.value = null
  await load(false)
}

function cancelEdit() {
  editingTodo.value = null
}

// ---- 分组管理 ----
async function handleAddGroup() {
  if (!canEdit.value) return
  const name = newGroupName.value.trim()
  if (!name) return
  addingGroup.value = true
  try {
    await createGroup(name, projectId.value as number)
    newGroupName.value = ''
    showAddGroup.value = false
    await load(false)
  } finally {
    addingGroup.value = false
  }
}

function startEditGroup(section: GroupSection) {
  if (section.isUngrouped || !canEdit.value) return
  editingGroupKey.value = section.key
  editingGroupName.value = section.name
}

async function handleEditGroupSave() {
  const key = editingGroupKey.value
  const name = editingGroupName.value.trim()
  if (!key || !name) {
    editingGroupKey.value = null
    return
  }
  const id = Number(key)
  try {
    await updateGroup(id, name)
  } finally {
    editingGroupKey.value = null
    await load(false)
  }
}

function cancelEditGroup() {
  editingGroupKey.value = null
}

async function handleDeleteGroup(section: GroupSection) {
  if (section.isUngrouped || !canManage.value) return
  const ok = await askConfirm({
    title: '删除分组',
    message: `确定删除分组「${section.name}」吗？`,
    detail: '该分组下的待办会移入「未分组」，不会被删除。',
    confirmText: '删除分组',
  })
  if (!ok) return
  await deleteGroup(section.groupId as number)
  await load(false)
}

// ---- 待办拖拽：分组内排序 + 跨分组移动 ----
const dragTodoId = ref<number | null>(null)
const dragFromGroupId = ref<number | null>(null)
const dragOverTodoId = ref<number | null>(null)
const dragOverPos = ref<'before' | 'after' | null>(null)
const dragHoverGroupId = ref<number | null>(null)
let todoReorderGen = 0

function clearTodoDragOver() {
  dragOverTodoId.value = null
  dragOverPos.value = null
}
function clearTodoDragState() {
  dragTodoId.value = null
  dragFromGroupId.value = null
  dragOverTodoId.value = null
  dragOverPos.value = null
  dragHoverGroupId.value = null
}

function onTodoDragStart(todo: Todo, e: DragEvent) {
  if (!canReorder.value) {
    e.preventDefault()
    return
  }
  dragTodoId.value = todo.id
  dragFromGroupId.value = todo.group_id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(todo.id))
  }
}

function onTodoDragOver(todo: Todo, groupId: number | null, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
  if (!canReorder.value || dragTodoId.value === null || dragTodoId.value === todo.id) {
    clearTodoDragOver()
    return
  }
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  dragOverPos.value = e.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
  dragOverTodoId.value = todo.id
  dragHoverGroupId.value = groupId
}

function onTodoDrop(todo: Todo, _groupId: number | null, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  const fromId = dragTodoId.value
  const fromGid = dragFromGroupId.value
  const pos = dragOverPos.value
  clearTodoDragState()
  if (!canReorder.value || fromId === null || fromId === todo.id || pos === null) return
  dropOnTodo(todo, pos, fromId, fromGid)
}

function onTodoDragEnd() {
  clearTodoDragState()
}

// 拖到分组空白区域 → 移动到该分组末尾
function onGroupAreaDragOver(groupId: number | null, e: DragEvent) {
  e.preventDefault()
  if (!canReorder.value || dragTodoId.value === null) return
  dragHoverGroupId.value = groupId
  clearTodoDragOver()
}
function onGroupAreaDrop(groupId: number | null, e: DragEvent) {
  e.preventDefault()
  const fromId = dragTodoId.value
  const fromGid = dragFromGroupId.value
  clearTodoDragState()
  if (!canReorder.value || fromId === null) return
  if (fromGid === groupId) return // 同组末尾无变化
  dropOnGroupEnd(groupId, fromId, fromGid)
}

// 计算目标分组的新顺序（含被移动项），并写回
function dropOnTodo(
  target: Todo,
  pos: 'before' | 'after',
  fromId: number,
  fromGid: number | null,
) {
  const toGid = target.group_id
  const targetList = filteredTodos.value
    .filter((t) => t.group_id === toGid)
    .sort((a, b) => a.sort_order - b.sort_order)
  let ordered = targetList.map((t) => t.id)
  if (fromGid === toGid) ordered = ordered.filter((id) => id !== fromId)
  const idx = ordered.indexOf(target.id)
  if (idx === -1) return
  const insertAt = pos === 'after' ? idx + 1 : idx
  ordered.splice(insertAt, 0, fromId)
  void persistTodoMove(fromId, fromGid, toGid, ordered)
}

function dropOnGroupEnd(
  toGid: number | null,
  fromId: number,
  fromGid: number | null,
) {
  const targetList = filteredTodos.value
    .filter((t) => t.group_id === toGid)
    .sort((a, b) => a.sort_order - b.sort_order)
  const ordered = targetList.map((t) => t.id)
  ordered.push(fromId)
  void persistTodoMove(fromId, fromGid, toGid, ordered)
}

function applyLocalMove(toGid: number | null, ordered: number[]) {
  const orderMap = new Map<number, number>(ordered.map((id, i) => [id, i]))
  todos.value = todos.value.map((t) =>
    orderMap.has(t.id)
      ? { ...t, group_id: toGid, sort_order: orderMap.get(t.id) as number }
      : t,
  )
}

async function persistTodoMove(
  fromId: number,
  fromGid: number | null,
  toGid: number | null,
  ordered: number[],
) {
  const gen = ++todoReorderGen
  applyLocalMove(toGid, ordered) // 乐观更新
  try {
    if (fromGid !== toGid) {
      await updateTodo(fromId, { group_id: toGid }) // 跨分组先改归属
    }
    const { data } = await reorderTodos(projectId.value as number, toGid, ordered)
    if (gen === todoReorderGen) todos.value = data
  } catch {
    if (gen === todoReorderGen) await load(false)
  }
}

// ---- 分组排序拖拽 ----
const dragGroupId = ref<number | null>(null)
const dragOverGroupId = ref<number | null>(null)
const dragOverGroupPos = ref<'before' | 'after' | null>(null)
let groupReorderGen = 0

function clearGroupDragState() {
  dragGroupId.value = null
  dragOverGroupId.value = null
  dragOverGroupPos.value = null
}

function onGroupDragStart(group: Group, e: DragEvent) {
  if (!canEdit.value) {
    e.preventDefault()
    return
  }
  dragGroupId.value = group.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(group.id))
  }
}

function onGroupDragOver(group: Group, e: DragEvent) {
  e.preventDefault()
  if (dragGroupId.value === null || dragGroupId.value === group.id) {
    dragOverGroupId.value = null
    dragOverGroupPos.value = null
    return
  }
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  dragOverGroupPos.value = e.clientX < rect.left + rect.width / 2 ? 'before' : 'after'
  dragOverGroupId.value = group.id
}

function onGroupDrop(group: Group, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  const fromId = dragGroupId.value
  const pos = dragOverGroupPos.value
  clearGroupDragState()
  if (fromId === null || fromId === group.id || pos === null) return
  moveGroup(fromId, group.id, pos)
}

function onGroupDragEnd() {
  clearGroupDragState()
}

function moveGroup(fromId: number, targetId: number, pos: 'before' | 'after') {
  const list = [...groups.value]
  const fromIdx = list.findIndex((g) => g.id === fromId)
  if (fromIdx === -1) return
  const [moved] = list.splice(fromIdx, 1)
  let targetIdx = list.findIndex((g) => g.id === targetId)
  if (targetIdx === -1) return
  if (pos === 'after') targetIdx += 1
  list.splice(targetIdx, 0, moved)
  void persistGroupOrder(list)
}

async function persistGroupOrder(list: Group[]) {
  const gen = ++groupReorderGen
  groups.value = list // 乐观更新
  try {
    const { data } = await reorderGroups(projectId.value as number, list.map((g) => g.id))
    if (gen === groupReorderGen) groups.value = data
  } catch {
    if (gen === groupReorderGen) await load(false)
  }
}

// ---- 项目设置（管理员及以上） ----
const showSettings = ref(false)
const savingSettings = ref(false)
const settingsError = ref('')
const settingsName = ref('')
const settingsDescription = ref('')

function openSettings() {
  if (!canManage.value) return
  settingsName.value = projectName.value
  settingsDescription.value = projectDescription.value ?? ''
  settingsError.value = ''
  showSettings.value = true
}

function closeSettings() {
  if (savingSettings.value) return
  showSettings.value = false
}

async function saveSettings() {
  const name = settingsName.value.trim()
  if (!name || projectId.value === null || !canManage.value) return
  savingSettings.value = true
  settingsError.value = ''
  try {
    const { data } = await updateProject(projectId.value, name, {
      description: settingsDescription.value.trim() || null,
    })
    projectName.value = data.name
    projectDescription.value = data.description
    showSettings.value = false
  } catch (err) {
    settingsError.value = apiError(err, '保存失败，请稍后再试')
  } finally {
    savingSettings.value = false
  }
}

// ---- 成员管理 ----
function apiError(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' && detail ? detail : fallback
}

async function loadMembers() {
  if (projectId.value === null) return
  const { data } = await listProjectMembers(projectId.value)
  members.value = data
  memberCount.value = data.length
}

async function openMembers() {
  memberError.value = ''
  addMemberForm.username = ''
  addMemberForm.role = 'editor'
  showMembers.value = true
  try {
    await loadMembers()
  } catch (err) {
    memberError.value = apiError(err, '成员列表加载失败')
  }
}

function closeMembers() {
  if (memberBusy.value || addingMember.value) return
  showMembers.value = false
}

function canEditMember(m: ProjectMember): boolean {
  if (!canManage.value || m.role === 'owner' || m.is_owner) return false
  if (isOwner.value) return true
  return m.role !== 'admin'
}

function canRemoveMember(m: ProjectMember): boolean {
  if (m.user_id === myUserId.value) return m.role !== 'owner'
  if (!canManage.value || m.role === 'owner' || m.is_owner) return false
  if (isOwner.value) return true
  return m.role !== 'admin'
}

async function submitAddMember() {
  const username = addMemberForm.username.trim()
  if (!username || !canManage.value || projectId.value === null) return
  addingMember.value = true
  memberError.value = ''
  try {
    await addProjectMember(projectId.value, username, addMemberForm.role)
    addMemberForm.username = ''
    await loadMembers()
  } catch (err) {
    memberError.value = apiError(err, '邀请失败，请稍后再试')
  } finally {
    addingMember.value = false
  }
}

async function changeMemberRole(m: ProjectMember, event: Event) {
  const role = (event.target as HTMLSelectElement).value as Exclude<ProjectRole, 'owner'>
  if (projectId.value === null || role === m.role) return
  memberBusy.value = true
  memberError.value = ''
  try {
    await updateProjectMemberRole(projectId.value, m.user_id, role)
    await loadMembers()
  } catch (err) {
    memberError.value = apiError(err, '修改角色失败')
    await loadMembers()
  } finally {
    memberBusy.value = false
  }
}

async function removeMember(m: ProjectMember) {
  if (projectId.value === null) return
  const self = m.user_id === myUserId.value
  const ok = await askConfirm({
    title: self ? '退出项目' : '移除成员',
    message: self
      ? `退出「${projectName.value || '该项目'}」后，需要重新被邀请才能继续协作。`
      : `移除后「${m.username}」将失去本项目的访问权限。`,
    confirmText: self ? '确认退出' : '移除',
  })
  if (!ok) return
  memberBusy.value = true
  memberError.value = ''
  try {
    await removeProjectMember(projectId.value, m.user_id)
    if (self) {
      router.push('/')
      return
    }
    await loadMembers()
  } catch (err) {
    memberError.value = apiError(err, self ? '退出失败' : '移除失败')
  } finally {
    memberBusy.value = false
  }
}

async function transferOwnership(m: ProjectMember) {
  if (!isOwner.value || projectId.value === null) return
  const ok = await askConfirm({
    title: '转让项目所有权',
    message: `确定把项目所有权转让给「${m.username}」吗？`,
    detail: '转让后你会变成管理员。',
    confirmText: '确认转让',
    tone: 'primary',
  })
  if (!ok) return
  memberBusy.value = true
  memberError.value = ''
  try {
    const { data } = await transferProject(projectId.value, m.user_id)
    members.value = data
    memberCount.value = data.length
    projectRole.value = data.find((x) => x.user_id === myUserId.value)?.role ?? 'admin'
  } catch (err) {
    memberError.value = apiError(err, '转让失败')
  } finally {
    memberBusy.value = false
  }
}

// ESC 关闭弹窗
function handleKeydown(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  if (showAddModal.value) closeAddModal()
  if (editingTodo.value) cancelEdit()
  if (showMembers.value) closeMembers()
  if (showSettings.value) closeSettings()
}

function handleLogout() {
  clearAuth()
  router.push('/login')
}

onMounted(async () => {
  window.addEventListener('keydown', handleKeydown)
  await fetchUser()
  await loadProject()
  await Promise.all([load(), loadMembers().catch(() => undefined)])
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})

watch(projectId, async () => {
  projectRole.value = null
  memberCount.value = 0
  members.value = []
  projectStats.value = { total: 0, pending: 0, completed: 0, groups: [] }
  await loadProject()
  groups.value = []
  todos.value = []
  await Promise.all([load(), loadMembers().catch(() => undefined)])
})
</script>

<template>
  <div class="app-layout">
    <header class="app-header">
      <h1 class="crumb">
        <router-link to="/" class="crumb-link">工作区</router-link>
        <span class="crumb-sep">/</span>
        <span>{{ projectName || '加载中...' }}</span>
      </h1>
      <div class="header-right">
        <button v-if="canManage" class="btn-secondary settings-btn" @click="openSettings">
          项目设置
        </button>
        <button
          v-if="projectRole"
          class="role-chip"
          :class="`role-${projectRole}`"
          title="查看成员与权限"
          @click="openMembers"
        >
          {{ roleText(projectRole) }} · {{ memberCount }} 人
        </button>
        <div v-if="members.length" class="member-stack-slot">
          <MemberAvatarStack
            :members="members"
            :current-user-id="myUserId"
            :size="30"
            :max-count="6"
          />
        </div>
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
              :user-id="myUserId"
              :size="28"
              :ring="false"
            />
            <span class="user-me-name">{{ myName }}</span>
          </button>
          <button class="btn-link" @click="handleLogout">退出</button>
        </div>
      </div>
    </header>

    <ProfileDialog
      :open="showProfile"
      :user="authState.user"
      @close="showProfile = false"
      @saved="loadMembers"
    />

    <div v-if="!projectError && projectRole === 'viewer'" class="readonly-banner">
      你以只读身份参与本项目，可以查看全部内容，但不能修改。
    </div>

    <div v-if="projectError" class="project-error">
      项目不存在或无权访问。<router-link to="/" class="btn-link">返回工作区列表</router-link>
    </div>

    <template v-if="!projectError">
    <div class="toolbar">
      <div class="filters">
        <label>
          状态：
          <select v-model="filterCompleted" @change="load(false)">
            <option value="all">全部</option>
            <option value="false">未完成</option>
            <option value="true">已完成</option>
          </select>
        </label>
        <label>
          优先级：
          <select v-model="filterPriority" @change="load(false)">
            <option value="all">全部</option>
            <option v-for="p in 5" :key="p" :value="String(p)">{{ p }}</option>
          </select>
        </label>
      </div>
      <div class="stats">
        共 {{ stats.total }} 项 / 已完成 {{ stats.done }} / 待办 {{ stats.pending }}
      </div>
    </div>

    <!-- 新建待办弹窗 -->
    <div v-if="showAddModal" class="modal-overlay" @click.self="closeAddModal">
      <div class="modal-card">
        <div class="modal-head">
          <div class="modal-title">
            <h3>新建待办</h3>
            <span class="modal-sub">{{ groupLabel(newGroupId) }}</span>
          </div>
          <button type="button" class="modal-close" title="关闭" @click="closeAddModal">&#10005;</button>
        </div>
        <form @submit.prevent="handleAdd">
          <div class="form-group">
            <label for="add-title">标题</label>
            <input
              id="add-title"
              ref="addTitleInput"
              v-model="newTitle"
              type="text"
              placeholder="要做什么？"
              required
              maxlength="200"
            />
          </div>
          <div class="form-group">
            <label for="add-desc">描述</label>
            <input
              id="add-desc"
              v-model="newDescription"
              type="text"
              placeholder="补充说明（可选）"
              maxlength="500"
            />
          </div>
          <div class="form-group">
            <label>优先级</label>
            <div class="priority-pills">
              <button
                v-for="p in 5"
                :key="p"
                type="button"
                class="pill"
                :class="{ active: newPriority === p }"
                :style="newPriority === p ? { background: priorityColors[p], borderColor: priorityColors[p] } : undefined"
                @click="newPriority = p"
              >
                {{ priorityLabels[p] }}
              </button>
            </div>
          </div>
          <div class="form-group">
            <label for="add-group">分组</label>
            <select id="add-group" v-model="newGroupId">
              <option :value="null">未分组</option>
              <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
            </select>
          </div>
          <div class="form-group">
            <label>卡片颜色</label>
            <TodoColorPicker v-model="newColor" />
          </div>
          <div class="modal-actions">
            <button type="button" class="btn-secondary" @click="closeAddModal">取消</button>
            <button type="submit" class="btn-primary" :disabled="adding">
              {{ adding ? '添加中...' : '添加' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <div v-if="editingTodo" class="modal-overlay" @click.self="cancelEdit">
      <div class="modal-card">
        <div class="modal-head">
          <div class="modal-title">
            <h3>编辑待办</h3>
            <span class="modal-sub">{{ groupLabel(editGroupId) }}</span>
          </div>
          <button type="button" class="modal-close" title="关闭" @click="cancelEdit">&#10005;</button>
        </div>
        <form @submit.prevent="handleEditSave">
          <div class="form-group">
            <label for="edit-title">标题</label>
            <input id="edit-title" v-model="editTitle" type="text" required maxlength="200" />
          </div>
          <div class="form-group">
            <label for="edit-desc">描述</label>
            <input id="edit-desc" v-model="editDescription" type="text" maxlength="500" />
          </div>
          <div class="form-group">
            <label>优先级</label>
            <div class="priority-pills">
              <button
                v-for="p in 5"
                :key="p"
                type="button"
                class="pill"
                :class="{ active: editPriority === p }"
                :style="editPriority === p ? { background: priorityColors[p], borderColor: priorityColors[p] } : undefined"
                @click="editPriority = p"
              >
                {{ priorityLabels[p] }}
              </button>
            </div>
          </div>
          <div class="form-group">
            <label for="edit-group">分组</label>
            <select id="edit-group" v-model="editGroupId">
              <option :value="null">未分组</option>
              <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
            </select>
          </div>
          <div class="form-group">
            <label>卡片颜色</label>
            <TodoColorPicker v-model="editColor" />
          </div>
          <div class="modal-actions">
            <button type="button" class="btn-secondary" @click="cancelEdit">取消</button>
            <button type="submit" class="btn-primary">保存</button>
          </div>
        </form>
      </div>
    </div>

    <!-- 分组管理 -->
    <div v-if="canEdit" class="groups-bar">
      <button class="btn-secondary" @click="showAddGroup = !showAddGroup">
        {{ showAddGroup ? '取消' : '+ 新建分组' }}
      </button>
      <div v-if="showAddGroup" class="add-group-form">
        <input
          v-model="newGroupName"
          type="text"
          placeholder="分组名称"
          maxlength="100"
          @keyup.enter="handleAddGroup"
        />
        <button type="button" :disabled="addingGroup" class="btn-primary" @click="handleAddGroup">
          {{ addingGroup ? '添加中...' : '添加' }}
        </button>
      </div>
    </div>

    <div v-if="loading" class="loading">加载中...</div>

    <template v-else>
      <p class="drag-hint">
        {{
          !canEdit
            ? '只读成员不能调整顺序或修改内容'
            : canReorder
              ? '提示：拖动列表项可调整顺序或移入其他分组；拖动分组标题可排序分组'
              : '调整顺序前请先清除筛选条件'
        }}
      </p>

      <div class="board">
        <div
          v-for="section in groupedSections"
          :key="section.key"
          class="group-section"
          :class="{ 'drag-over-group': dragHoverGroupId === section.groupId && dragTodoId !== null }"
        >
        <div
          class="group-header"
          :class="{
            'group-dragging': dragGroupId === section.groupId,
            'group-drag-over-before':
              dragOverGroupId === section.groupId && dragOverGroupPos === 'before',
            'group-drag-over-after':
              dragOverGroupId === section.groupId && dragOverGroupPos === 'after',
          }"
          :draggable="!section.isUngrouped && canEdit"
          @dragstart="section.isUngrouped ? null : onGroupDragStart(groups.find((g) => g.id === section.groupId)!, $event)"
          @dragover="section.isUngrouped ? null : onGroupDragOver(groups.find((g) => g.id === section.groupId)!, $event)"
          @drop="section.isUngrouped ? null : onGroupDrop(groups.find((g) => g.id === section.groupId)!, $event)"
          @dragend="onGroupDragEnd"
        >
          <button class="collapse-btn" @click="toggleCollapse(section.key)">
            {{ isCollapsed(section.key) ? '▸' : '▾' }}
          </button>
          <template v-if="editingGroupKey === section.key">
            <input
              v-model="editingGroupName"
              class="group-name-input"
              type="text"
              maxlength="100"
              @keyup.enter="handleEditGroupSave"
              @blur="handleEditGroupSave"
            />
            <button class="btn-link" @click="cancelEditGroup">取消</button>
          </template>
          <template v-else>
            <span class="group-title">{{ section.name }}</span>
            <CountBadge
              class="group-count"
              :total="groupStatsOf(section.groupId).total"
              :pending="groupStatsOf(section.groupId).pending"
              size="sm"
            />
          </template>
          <div
            v-if="!section.isUngrouped && editingGroupKey !== section.key && (canEdit || canManage)"
            class="group-actions"
          >
            <button v-if="canEdit" class="btn-icon" title="重命名" @click="startEditGroup(section)">
              &#9998;
            </button>
            <button
              v-if="canManage"
              class="btn-icon btn-danger"
              title="删除分组"
              @click="handleDeleteGroup(section)"
            >
              &#10005;
            </button>
          </div>
        </div>

        <ul
          v-if="!isCollapsed(section.key)"
          class="todo-list"
          @dragover="onGroupAreaDragOver(section.groupId, $event)"
          @drop="onGroupAreaDrop(section.groupId, $event)"
        >
          <TodoItem
            v-for="todo in section.todos"
            :key="todo.id"
            :todo="todo"
            :can-edit="canEdit"
            :can-delete="canDeleteTodo(todo)"
            :draggable="canReorder"
            :class="[
              'todo-row',
              {
                dragging: dragTodoId === todo.id,
                'drag-over-before': dragOverTodoId === todo.id && dragOverPos === 'before',
                'drag-over-after': dragOverTodoId === todo.id && dragOverPos === 'after',
              },
            ]"
            @dragstart="onTodoDragStart(todo, $event)"
            @dragover="onTodoDragOver(todo, section.groupId, $event)"
            @drop="onTodoDrop(todo, section.groupId, $event)"
            @dragend="onTodoDragEnd"
            @toggle="handleToggle"
            @edit="startEdit"
            @delete="handleDelete"
          />
          <li v-if="section.todos.length === 0" class="empty-group">
            {{ canEdit ? '拖拽待办到此处，或点击下方添加' : '暂无待办' }}
          </li>
          <li
            v-if="canEdit"
            class="add-card"
            role="button"
            tabindex="0"
            :aria-label="`在「${section.name}」中添加待办`"
            @click="openAddModal(section.groupId)"
            @keydown.enter.prevent="openAddModal(section.groupId)"
            @keydown.space.prevent="openAddModal(section.groupId)"
          >
            <span class="add-plus">+</span>
            添加待办
          </li>
        </ul>
        </div>
      </div>
    </template>
    </template>

    <!-- 项目设置 -->
    <div v-if="showSettings" class="modal-overlay" @click.self="closeSettings">
      <div class="modal-card" @click.stop>
        <div class="modal-head">
          <div class="modal-title">
            <h3>项目设置</h3>
            <span class="modal-sub">管理员及以上可以修改项目信息</span>
          </div>
          <button type="button" class="modal-close" title="关闭" @click="closeSettings">
            &#10005;
          </button>
        </div>
        <p v-if="settingsError" class="member-error">{{ settingsError }}</p>
        <form @submit.prevent="saveSettings">
          <div class="form-group">
            <label for="project-name">项目名称</label>
            <input
              id="project-name"
              v-model="settingsName"
              type="text"
              maxlength="100"
              required
            />
          </div>
          <div class="form-group">
            <label for="project-desc">项目描述</label>
            <input
              id="project-desc"
              v-model="settingsDescription"
              type="text"
              maxlength="500"
              placeholder="一句话说明这个项目（可选）"
            />
          </div>
          <div class="modal-actions">
            <button type="button" class="btn-secondary" @click="closeSettings">取消</button>
            <button
              type="submit"
              class="btn-primary"
              :disabled="savingSettings || !settingsName.trim()"
            >
              {{ savingSettings ? '保存中...' : '保存' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- 成员与权限 -->
    <div v-if="showMembers" class="modal-overlay" @click.self="closeMembers">
      <div class="modal-card member-modal" @click.stop>
        <div class="modal-head">
          <div class="modal-title">
            <h3>项目成员</h3>
            <span class="modal-sub">{{ memberCount }} 人 · 我是{{ roleText(projectRole) }}</span>
          </div>
          <button type="button" class="modal-close" title="关闭" @click="closeMembers">&#10005;</button>
        </div>

        <p v-if="memberError" class="member-error">{{ memberError }}</p>

        <ul class="member-list">
          <li v-for="m in members" :key="m.user_id" class="member-row">
            <UserAvatar
              :name="m.nickname || m.username"
              :src="m.avatar_url"
              :user-id="m.user_id"
              :size="30"
              :ring="false"
            />
            <div class="member-info">
              <div class="member-name">
                {{ m.nickname || m.username }}
                <span v-if="m.user_id === myUserId" class="self-tag">我</span>
              </div>
              <div class="member-email">{{ m.email }} · @{{ m.username }}</div>
            </div>
            <select
              v-if="canEditMember(m)"
              class="member-role-select"
              :value="m.role"
              :disabled="memberBusy"
              @change="changeMemberRole(m, $event)"
            >
              <option v-for="r in assignableRoles" :key="r" :value="r">{{ roleText(r) }}</option>
            </select>
            <span v-else class="role-tag" :class="`role-${m.role}`">{{ roleText(m.role) }}</span>
            <button
              v-if="isOwner && m.user_id !== myUserId && !m.is_owner"
              class="btn-link transfer-btn"
              title="把项目所有权转让给对方"
              @click="transferOwnership(m)"
            >
              转让
            </button>
            <button
              v-if="canRemoveMember(m)"
              class="btn-icon btn-danger"
              :title="m.user_id === myUserId ? '退出项目' : '移除成员'"
              @click="removeMember(m)"
            >
              &#10005;
            </button>
          </li>
        </ul>

        <form v-if="canManage" class="member-add" @submit.prevent="submitAddMember">
          <input
            v-model="addMemberForm.username"
            type="text"
            placeholder="用户名或注册邮箱"
            maxlength="100"
          />
          <select v-model="addMemberForm.role">
            <option v-for="r in assignableRoles" :key="r" :value="r">{{ roleText(r) }}</option>
          </select>
          <button
            type="submit"
            class="btn-primary"
            :disabled="addingMember || !addMemberForm.username.trim()"
          >
            {{ addingMember ? '邀请中...' : '邀请' }}
          </button>
        </form>

        <p class="member-hint">
          只读：仅可查看 · 读写：可编辑，只能删自己创建的待办 · 管理员：管理成员、删除任意内容 ·
          所有者：可删除项目、转让所有权
        </p>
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
.app-layout {
  height: 100vh;
  display: flex;
  flex-direction: column;
  padding: 1rem;
  box-sizing: border-box;
  background: #f4f5f7;
  overflow: hidden;
}
.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  row-gap: 0.4rem;
  margin-bottom: 1rem;
  flex-shrink: 0;
}
.app-header h1 {
  font-size: 1.4rem;
  color: #2c3e50;
  margin: 0;
  letter-spacing: 0.02em;
}
.crumb {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
}
.crumb > span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.crumb-link {
  color: #4a90d9;
}
.crumb-link:hover {
  text-decoration: underline;
}
.crumb-sep {
  color: #bbb;
}
.project-error {
  background: #fff3cd;
  border: 1px solid #ffe69c;
  color: #8a6d3b;
  border-radius: 8px;
  padding: 0.75rem 1rem;
  margin-bottom: 0.75rem;
  font-size: 0.9rem;
}
.header-right {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 0.55rem;
  flex: 1 1 auto;
  min-width: 0;
  margin-left: 1rem;
}
.header-right > .btn-secondary,
.header-right > .role-chip {
  flex-shrink: 0;
}
.member-stack-slot {
  display: flex;
  justify-content: flex-end;
  flex: 1 1 auto;
  min-width: 0;
  /* 头像堆叠最多占这么宽，屏幕越窄配额越小，头像数量随之下调 */
  max-width: 168px;
}

@media (max-width: 1024px) {
  .member-stack-slot {
    max-width: 132px;
  }
}

@media (max-width: 768px) {
  .member-stack-slot {
    max-width: 110px;
  }
}

@media (max-width: 560px) {
  .member-stack-slot {
    max-width: 88px;
  }
}

@media (max-width: 420px) {
  .member-stack-slot {
    max-width: 66px;
  }
}
.user-info {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: #666;
  flex-shrink: 0;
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
  font-size: 0.9rem;
  padding: 0;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
  margin-bottom: 0.75rem;
  padding: 0.6rem 0.75rem;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
  flex-shrink: 0;
}
.filters {
  display: flex;
  gap: 1rem;
}
.filters label {
  font-size: 0.85rem;
  color: #555;
}
.filters select {
  padding: 0.3rem 0.5rem;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: #fff;
}
.stats {
  flex: 1;
  text-align: center;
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
  transition: background 0.15s;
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
  padding: 0.45rem 0.9rem;
  cursor: pointer;
  font-size: 0.85rem;
  transition: background 0.15s;
}
.btn-secondary:hover {
  background: #f0f6ff;
}
.loading {
  text-align: center;
  color: #999;
  padding: 3rem 0;
  flex: 1;
}
/* ===== 弹窗 ===== */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 1rem;
  z-index: 100;
  animation: overlay-in 0.15s ease-out;
}
.modal-card {
  background: #fff;
  border-radius: 14px;
  padding: 1.1rem 1.35rem 1.25rem;
  width: 100%;
  max-width: 430px;
  box-shadow: 0 18px 48px rgba(15, 23, 42, 0.28);
  animation: card-in 0.18s cubic-bezier(0.2, 0.9, 0.3, 1.2);
}
@keyframes overlay-in {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
@keyframes card-in {
  from {
    opacity: 0;
    transform: translateY(10px) scale(0.98);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 1rem;
}
.modal-title h3 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 600;
  color: #1f2d3d;
}
.modal-sub {
  display: block;
  margin-top: 0.15rem;
  font-size: 0.75rem;
  color: #97a3b0;
}
.modal-close {
  background: none;
  border: none;
  cursor: pointer;
  color: #a3adb8;
  font-size: 0.8rem;
  line-height: 1;
  padding: 0.35rem;
  border-radius: 6px;
  transition: background 0.12s, color 0.12s;
}
.modal-close:hover {
  background: #f2f4f7;
  color: #55606b;
}
.form-group {
  margin-bottom: 0.85rem;
}
.form-group > label {
  display: block;
  margin-bottom: 0.35rem;
  font-size: 0.78rem;
  font-weight: 500;
  color: #66707b;
}
.form-group input[type='text'],
.form-group select {
  width: 100%;
  padding: 0.5rem 0.7rem;
  border: 1px solid #dde3ea;
  border-radius: 8px;
  font-size: 0.9rem;
  box-sizing: border-box;
  background: #fff;
  color: #2c3e50;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.form-group input[type='text']:focus,
.form-group select:focus {
  outline: none;
  border-color: #4a90d9;
  box-shadow: 0 0 0 3px rgba(74, 144, 217, 0.15);
}
.priority-pills {
  display: flex;
  gap: 0.4rem;
}
.pill {
  flex: 1;
  padding: 0.35rem 0;
  font-size: 0.78rem;
  font-weight: 600;
  color: #6b7785;
  background: #f4f6f9;
  border: 1px solid transparent;
  border-radius: 7px;
  cursor: pointer;
  transition: background 0.12s, color 0.12s, transform 0.08s;
}
.pill:hover {
  background: #eaeef4;
}
.pill.active {
  color: #fff;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.15);
}
.modal-actions {
  display: flex;
  gap: 0.6rem;
  justify-content: flex-end;
  margin-top: 1.1rem;
}
.drag-hint {
  text-align: center;
  font-size: 0.75rem;
  color: #aaa;
  margin: 0 0 0.5rem 0;
  flex-shrink: 0;
}

/* ===== 协作与权限 ===== */
.header-right {
  display: flex;
  align-items: center;
  gap: 0.9rem;
}
.role-chip {
  border: 1px solid transparent;
  border-radius: 999px;
  padding: 0.25rem 0.7rem;
  font-size: 0.78rem;
  cursor: pointer;
  background: #eef2f7;
  color: #5b6774;
  transition: filter 0.15s;
}
.role-chip:hover {
  filter: brightness(0.96);
}
.role-chip.role-owner {
  background: #e8f0fe;
  color: #2f6fbf;
}
.role-chip.role-admin {
  background: #fdf0e6;
  color: #b06a2b;
}
.role-chip.role-editor {
  background: #eaf6ee;
  color: #3d8455;
}
.role-chip.role-viewer {
  background: #f1f2f4;
  color: #6b7785;
}
.readonly-banner {
  margin-bottom: 0.6rem;
  padding: 0.5rem 0.85rem;
  border-radius: 8px;
  background: #fff8e6;
  border: 1px solid #f5e2b0;
  color: #8a6d3b;
  font-size: 0.82rem;
  flex-shrink: 0;
}
.member-modal {
  max-width: 480px;
}
.member-error {
  margin: 0 0 0.75rem;
  padding: 0.45rem 0.65rem;
  border-radius: 6px;
  background: #fdecea;
  color: #c0392b;
  font-size: 0.8rem;
}
.member-list {
  list-style: none;
  margin: 0 0 0.9rem;
  padding: 0;
  max-height: 300px;
  overflow-y: auto;
}
.member-row {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.5rem 0.15rem;
  border-bottom: 1px solid #f1f3f6;
}
.member-row:last-child {
  border-bottom: none;
}
.avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: #e8f0fe;
  color: #2f6fbf;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.85rem;
  font-weight: 600;
  flex-shrink: 0;
}
.member-info {
  flex: 1;
  min-width: 0;
}
.member-name {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.88rem;
  color: #2c3e50;
}
.self-tag {
  font-size: 0.68rem;
  color: #4a90d9;
  background: #eef4fd;
  border-radius: 4px;
  padding: 0 0.3rem;
}
.member-email {
  font-size: 0.72rem;
  color: #9aa4b2;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.role-tag {
  font-size: 0.72rem;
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
.member-role-select {
  padding: 0.25rem 0.4rem;
  border: 1px solid #dde3ea;
  border-radius: 6px;
  font-size: 0.78rem;
  background: #fff;
  color: #2c3e50;
}
.transfer-btn {
  font-size: 0.75rem;
  white-space: nowrap;
}
.member-add {
  display: flex;
  gap: 0.45rem;
}
.member-add input {
  flex: 1;
  min-width: 0;
  padding: 0.45rem 0.6rem;
  border: 1px solid #dde3ea;
  border-radius: 8px;
  font-size: 0.85rem;
}
.member-add input:focus {
  outline: none;
  border-color: #4a90d9;
  box-shadow: 0 0 0 3px rgba(74, 144, 217, 0.15);
}
.member-add select {
  padding: 0.45rem 0.5rem;
  border: 1px solid #dde3ea;
  border-radius: 8px;
  font-size: 0.85rem;
  background: #fff;
}
.member-hint {
  margin: 0.75rem 0 0;
  font-size: 0.72rem;
  line-height: 1.6;
  color: #9aa4b2;
}

/* ===== 看板布局 ===== */
.board {
  display: flex;
  gap: 0.875rem;
  overflow-x: auto;
  overflow-y: hidden;
  align-items: flex-start;
  flex: 1;
  min-height: 0;
  padding: 0.25rem 0.25rem 1rem;
}
.group-section {
  flex: 0 0 300px;
  display: flex;
  flex-direction: column;
  background: #ebecf0;
  border-radius: 10px;
  max-height: 100%;
  min-height: 0;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
  transition: background 0.15s, box-shadow 0.15s;
}
.group-section.drag-over-group {
  background: #dbeafe;
  box-shadow: 0 0 0 2px #4a90d9, 0 1px 3px rgba(0, 0, 0, 0.08);
}
.group-header {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.6rem 0.6rem 0.4rem;
  cursor: grab;
  user-select: none;
  flex-shrink: 0;
  border-radius: 10px 10px 0 0;
}
.group-header.group-dragging {
  opacity: 0.4;
  cursor: grabbing;
}
.group-header.group-drag-over-before {
  box-shadow: inset 3px 0 0 #4a90d9;
}
.group-header.group-drag-over-after {
  box-shadow: inset -3px 0 0 #4a90d9;
}
.collapse-btn {
  background: none;
  border: none;
  cursor: pointer;
  color: #888;
  font-size: 0.75rem;
  padding: 0 0.2rem;
  line-height: 1;
}
.group-title {
  font-weight: 600;
  color: #2c3e50;
  font-size: 0.9rem;
}
.group-count {
  margin-left: 0.1rem;
  flex-shrink: 0;
}
.group-name-input {
  padding: 0.2rem 0.4rem;
  border: 1px solid #4a90d9;
  border-radius: 4px;
  font-size: 0.85rem;
  flex: 1;
  min-width: 0;
}
.group-actions {
  margin-left: auto;
  display: flex;
  gap: 0.25rem;
  opacity: 0;
  transition: opacity 0.15s;
}
.group-header:hover .group-actions {
  opacity: 1;
}
.btn-icon {
  background: none;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  padding: 0.15rem 0.35rem;
  font-size: 0.75rem;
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

/* 看板列内容区：卡片纵向堆叠，可滚动 */
.todo-list {
  list-style: none;
  margin: 0;
  padding: 0 0.5rem 0.5rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  overflow-y: auto;
  flex: 1;
  min-height: 70px;
  scrollbar-width: thin;
}
.empty-group {
  text-align: center;
  color: #a3adb8;
  font-size: 0.75rem;
  padding: 0.5rem 0.25rem;
  font-style: italic;
}
.add-card {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  padding: 0.55rem 0.7rem;
  border: 1px dashed #c6ced8;
  border-radius: 7px;
  color: #7b8794;
  font-size: 0.82rem;
  cursor: pointer;
  background: transparent;
  user-select: none;
  transition: border-color 0.15s, color 0.15s, background 0.15s;
}
.add-card:hover,
.add-card:focus-visible {
  border-color: #4a90d9;
  color: #357abd;
  background: #f3f8ff;
  outline: none;
}
.add-plus {
  font-size: 1rem;
  font-weight: 600;
  line-height: 1;
}

/* 卡片：穿透 TodoItem 组件根元素 */
.todo-row {
  cursor: grab;
}
.todo-row.dragging {
  opacity: 0.4;
  cursor: grabbing;
}
:deep(.todo-item) {
  background: #fff;
  border-radius: 7px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
  border: none;
  border-left: 3px solid transparent;
  padding: 0.55rem 0.7rem;
  transition: box-shadow 0.15s, transform 0.08s;
}
:deep(.todo-item:hover) {
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.18);
}
.todo-row.drag-over-before {
  box-shadow: 0 -3px 0 #4a90d9, 0 1px 2px rgba(0, 0, 0, 0.12);
}
.todo-row.drag-over-after {
  box-shadow: 0 3px 0 #4a90d9, 0 1px 2px rgba(0, 0, 0, 0.12);
}

/* 分组管理条 */
.groups-bar {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  margin-bottom: 0.75rem;
  flex-shrink: 0;
}
.add-group-form {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}
.add-group-form input {
  padding: 0.4rem 0.6rem;
  border: 1px solid #d0d7de;
  border-radius: 6px;
  font-size: 0.85rem;
}

/* 看板横向滚动条美化 */
.board::-webkit-scrollbar {
  height: 10px;
}
.board::-webkit-scrollbar-thumb {
  background: #c1c7cf;
  border-radius: 5px;
}
.board::-webkit-scrollbar-thumb:hover {
  background: #a8b0ba;
}
.todo-list::-webkit-scrollbar {
  width: 6px;
}
.todo-list::-webkit-scrollbar-thumb {
  background: #c1c7cf;
  border-radius: 3px;
}
</style>
