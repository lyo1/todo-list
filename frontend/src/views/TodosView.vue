<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import {
  listTodos,
  createTodo,
  updateTodo,
  deleteTodo,
  reorderTodos,
  type Todo,
  type TodoCreate,
} from '../api/todos'
import { authState, clearAuth, fetchUser } from '../stores/auth'
import { useRouter } from 'vue-router'
import TodoItem from '../components/TodoItem.vue'

const router = useRouter()
const todos = ref<Todo[]>([])
const loading = ref(false)
const filterCompleted = ref<string>('all')
const filterPriority = ref<string>('all')

const newTitle = ref('')
const newDescription = ref('')
const newPriority = ref(1)
const showAddForm = ref(false)
const adding = ref(false)

const editingTodo = ref<Todo | null>(null)
const editTitle = ref('')
const editDescription = ref('')
const editPriority = ref(1)

const stats = computed(() => {
  const total = todos.value.length
  const done = todos.value.filter((t) => t.completed).length
  return { total, done, pending: total - done }
})

// 仅在未筛选时允许拖拽排序，避免只重排可见子集而打乱被隐藏项的顺序
const canReorder = computed(
  () => filterCompleted.value === 'all' && filterPriority.value === 'all',
)

// ---- 拖拽排序 ----
const dragId = ref<number | null>(null)
const dragOverId = ref<number | null>(null)
const dragOverPos = ref<'before' | 'after' | null>(null)
// 用于丢弃过期请求的结果，避免快速连续拖拽时旧响应覆盖新顺序
let reorderGen = 0

function onDragStart(todo: Todo, e: DragEvent) {
  dragId.value = todo.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(todo.id))
  }
}

function onDragOver(todo: Todo, e: DragEvent) {
  e.preventDefault()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
  if (!canReorder.value || dragId.value === null || dragId.value === todo.id) {
    dragOverId.value = null
    dragOverPos.value = null
    return
  }
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  dragOverPos.value = e.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
  dragOverId.value = todo.id
}

function onDrop(todo: Todo, e: DragEvent) {
  e.preventDefault()
  const fromId = dragId.value
  const pos = dragOverPos.value
  clearDragState()
  if (!canReorder.value || fromId === null || fromId === todo.id || pos === null) return
  moveItem(fromId, todo.id, pos)
}

function onDragEnd() {
  clearDragState()
}

function clearDragState() {
  dragId.value = null
  dragOverId.value = null
  dragOverPos.value = null
}

function moveItem(fromId: number, targetId: number, position: 'before' | 'after') {
  const list = [...todos.value]
  const fromIdx = list.findIndex((t) => t.id === fromId)
  if (fromIdx === -1) return
  const [moved] = list.splice(fromIdx, 1)
  let targetIdx = list.findIndex((t) => t.id === targetId)
  if (targetIdx === -1) return
  if (position === 'after') targetIdx += 1
  list.splice(targetIdx, 0, moved)
  void persistOrder(list)
}

async function persistOrder(list: Todo[]) {
  const gen = ++reorderGen
  todos.value = list // 乐观更新，先让视图响应
  try {
    const { data } = await reorderTodos(list.map((t) => t.id))
    if (gen === reorderGen) todos.value = data
  } catch {
    // 写回失败则回滚为服务端最新顺序
    if (gen === reorderGen) await load()
  }
}

async function load() {
  loading.value = true
  try {
    const params: Record<string, any> = { limit: 100 }
    if (filterCompleted.value !== 'all')
      params.completed = filterCompleted.value === 'true'
    if (filterPriority.value !== 'all')
      params.priority = Number(filterPriority.value)
    const { data } = await listTodos(params)
    todos.value = data
  } finally {
    loading.value = false
  }
}

async function handleAdd() {
  if (!newTitle.value.trim()) return
  adding.value = true
  try {
    const payload: TodoCreate = {
      title: newTitle.value.trim(),
      priority: newPriority.value,
    }
    if (newDescription.value.trim()) {
      payload.description = newDescription.value.trim()
    }
    await createTodo(payload)
    newTitle.value = ''
    newDescription.value = ''
    newPriority.value = 1
    showAddForm.value = false
    await load()
  } finally {
    adding.value = false
  }
}

async function handleToggle(todo: Todo) {
  await updateTodo(todo.id, { completed: !todo.completed })
  await load()
}

async function handleDelete(todo: Todo) {
  if (!confirm(`确定删除「${todo.title}」吗？`)) return
  await deleteTodo(todo.id)
  await load()
}

function startEdit(todo: Todo) {
  editingTodo.value = todo
  editTitle.value = todo.title
  editDescription.value = todo.description || ''
  editPriority.value = todo.priority
}

async function handleEditSave() {
  if (!editingTodo.value || !editTitle.value.trim()) return
  await updateTodo(editingTodo.value.id, {
    title: editTitle.value.trim(),
    description: editDescription.value.trim() || null,
    priority: editPriority.value,
  })
  editingTodo.value = null
  await load()
}

function cancelEdit() {
  editingTodo.value = null
}

function handleLogout() {
  clearAuth()
  router.push('/login')
}

onMounted(async () => {
  await fetchUser()
  await load()
})
</script>

<template>
  <div class="app-layout">
    <header class="app-header">
      <h1>Todo 管理</h1>
      <div class="user-info">
        <span v-if="authState.user">{{ authState.user.username }}</span>
        <button class="btn-link" @click="handleLogout">退出</button>
      </div>
    </header>

    <div class="toolbar">
      <div class="filters">
        <label>
          状态：
          <select v-model="filterCompleted" @change="load">
            <option value="all">全部</option>
            <option value="false">未完成</option>
            <option value="true">已完成</option>
          </select>
        </label>
        <label>
          优先级：
          <select v-model="filterPriority" @change="load">
            <option value="all">全部</option>
            <option v-for="p in 5" :key="p" :value="String(p)">{{ p }}</option>
          </select>
        </label>
      </div>
      <div class="stats">
        共 {{ stats.total }} 项 / 已完成 {{ stats.done }} / 待办 {{ stats.pending }}
      </div>
      <button class="btn-primary" @click="showAddForm = !showAddForm">
        {{ showAddForm ? '取消' : '+ 新建' }}
      </button>
    </div>

    <div v-if="showAddForm" class="add-form">
      <form @submit.prevent="handleAdd">
        <input
          v-model="newTitle"
          type="text"
          placeholder="待办标题"
          required
          maxlength="200"
        />
        <input
          v-model="newDescription"
          type="text"
          placeholder="描述（可选）"
          maxlength="500"
        />
        <label>
          优先级：
          <select v-model.number="newPriority">
            <option v-for="p in 5" :key="p" :value="p">{{ p }}</option>
          </select>
        </label>
        <button type="submit" :disabled="adding" class="btn-primary">
          {{ adding ? '添加中...' : '添加' }}
        </button>
      </form>
    </div>

    <div v-if="editingTodo" class="edit-modal-overlay" @click.self="cancelEdit">
      <div class="edit-modal">
        <h3>编辑待办</h3>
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
            <label for="edit-priority">优先级</label>
            <select id="edit-priority" v-model.number="editPriority">
              <option v-for="p in 5" :key="p" :value="p">{{ p }}</option>
            </select>
          </div>
          <div class="edit-actions">
            <button type="button" class="btn-secondary" @click="cancelEdit">取消</button>
            <button type="submit" class="btn-primary">保存</button>
          </div>
        </form>
      </div>
    </div>

    <div v-if="loading" class="loading">加载中...</div>
    <div v-else-if="todos.length === 0" class="empty">暂无待办事项</div>
    <template v-else>
      <p class="drag-hint">
        {{ canReorder ? '提示：按住列表项上下拖动可调整顺序' : '调整顺序前请先清除筛选条件' }}
      </p>
      <ul class="todo-list">
        <TodoItem
          v-for="todo in todos"
          :key="todo.id"
          :todo="todo"
          :draggable="canReorder"
          :class="[
            'todo-row',
            {
              dragging: dragId === todo.id,
              'drag-over-before': dragOverId === todo.id && dragOverPos === 'before',
              'drag-over-after': dragOverId === todo.id && dragOverPos === 'after',
            },
          ]"
          @dragstart="onDragStart(todo, $event)"
          @dragover="onDragOver(todo, $event)"
          @drop="onDrop(todo, $event)"
          @dragend="onDragEnd"
          @toggle="handleToggle"
          @edit="startEdit"
          @delete="handleDelete"
        />
      </ul>
    </template>
  </div>
</template>

<style scoped>
.app-layout {
  max-width: 720px;
  margin: 0 auto;
  padding: 1rem;
}
.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1.5rem;
}
.app-header h1 {
  font-size: 1.5rem;
  color: #333;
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
  font-size: 0.9rem;
  padding: 0;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
  margin-bottom: 1rem;
  padding: 0.75rem;
  background: #f8f9fa;
  border-radius: 6px;
}
.filters {
  display: flex;
  gap: 1rem;
}
.filters label {
  font-size: 0.9rem;
  color: #555;
}
.filters select {
  padding: 0.3rem 0.5rem;
  border: 1px solid #ddd;
  border-radius: 4px;
}
.stats {
  flex: 1;
  text-align: center;
  font-size: 0.85rem;
  color: #888;
}
.btn-primary {
  background: #4a90d9;
  color: #fff;
  border: none;
  border-radius: 4px;
  padding: 0.5rem 1rem;
  cursor: pointer;
  font-size: 0.9rem;
}
.btn-primary:hover:not(:disabled) {
  background: #357abd;
}
.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.btn-secondary {
  background: #e0e0e0;
  color: #333;
  border: none;
  border-radius: 4px;
  padding: 0.5rem 1rem;
  cursor: pointer;
  font-size: 0.9rem;
}
.add-form {
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 6px;
  padding: 1rem;
  margin-bottom: 1rem;
}
.add-form form {
  display: flex;
  gap: 0.75rem;
  align-items: center;
  flex-wrap: wrap;
}
.add-form input {
  padding: 0.5rem 0.75rem;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 0.9rem;
  flex: 1;
  min-width: 150px;
}
.add-form select {
  padding: 0.5rem;
  border: 1px solid #ddd;
  border-radius: 4px;
}
.add-form label {
  font-size: 0.9rem;
  color: #555;
}
.loading,
.empty {
  text-align: center;
  color: #999;
  padding: 3rem 0;
}
.todo-list {
  list-style: none;
  padding: 0;
  margin: 0;
}
.edit-modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 100;
}
.edit-modal {
  background: #fff;
  border-radius: 8px;
  padding: 1.5rem;
  width: 100%;
  max-width: 420px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
}
.edit-modal h3 {
  margin: 0 0 1rem 0;
  color: #333;
}
.edit-modal .form-group {
  margin-bottom: 0.75rem;
}
.edit-modal label {
  display: block;
  margin-bottom: 0.3rem;
  font-weight: 500;
  color: #555;
  font-size: 0.9rem;
}
.edit-modal input,
.edit-modal select {
  width: 100%;
  padding: 0.5rem 0.75rem;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 0.9rem;
  box-sizing: border-box;
}
.edit-actions {
  display: flex;
  gap: 0.75rem;
  justify-content: flex-end;
  margin-top: 1rem;
}
.drag-hint {
  text-align: center;
  font-size: 0.8rem;
  color: #999;
  margin: 0 0 0.5rem 0;
}
.todo-row {
  cursor: grab;
}
.todo-row.dragging {
  opacity: 0.4;
  cursor: grabbing;
}
.todo-row.drag-over-before {
  border-top: 2px solid #4a90d9;
}
.todo-row.drag-over-after {
  border-bottom: 2px solid #4a90d9;
}
</style>
