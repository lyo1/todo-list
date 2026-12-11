<script setup lang="ts">
import { computed } from 'vue'
import type { Todo } from '../api/todos'

const props = withDefaults(
  defineProps<{
    todo: Todo
    /** 能否编辑/勾选（editor 及以上） */
    canEdit?: boolean
    /** 能否删除（editor 只能删自己的，admin+ 可删任意） */
    canDelete?: boolean
  }>(),
  { canEdit: true, canDelete: true },
)

const emit = defineEmits<{
  toggle: [todo: Todo]
  edit: [todo: Todo]
  delete: [todo: Todo]
}>()

const priorityLabels = ['', 'P1', 'P2', 'P3', 'P4', 'P5']
const priorityColors = ['', '#e74c3c', '#e67e22', '#f1c40f', '#3498db', '#95a5a6']

// 自定义颜色：作为卡片左侧色条 + 极浅底色
const cardStyle = computed(() => {
  const color = props.todo.color
  if (!color) return {}
  return { backgroundColor: `${color}1f`, borderLeftColor: color }
})
</script>

<template>
  <li
    class="todo-item"
    :class="{ completed: todo.completed, colored: !!todo.color }"
    :style="cardStyle"
  >
    <input
      type="checkbox"
      :checked="todo.completed"
      :disabled="!canEdit"
      :aria-label="`标记「${todo.title}」为${todo.completed ? '未完成' : '已完成'}`"
      @change="emit('toggle', todo)"
    />
    <div class="todo-content">
      <div class="todo-title">
        <span>{{ todo.title }}</span>
        <span
          class="priority-badge"
          :style="{ background: priorityColors[todo.priority], color: '#fff' }"
        >
          {{ priorityLabels[todo.priority] }}
        </span>
      </div>
      <p v-if="todo.description" class="todo-desc">{{ todo.description }}</p>
    </div>
    <div v-if="canEdit || canDelete" class="todo-actions">
      <button v-if="canEdit" class="btn-icon" title="编辑" @click="emit('edit', todo)">&#9998;</button>
      <button v-if="canDelete" class="btn-icon btn-danger" title="删除" @click="emit('delete', todo)">
        &#10005;
      </button>
    </div>
  </li>
</template>

<style scoped>
.todo-item {
  display: flex;
  align-items: flex-start;
  gap: 0.75rem;
  padding: 0.75rem;
  border-bottom: 1px solid #eee;
  border-left: 3px solid transparent;
  transition: background 0.15s, border-color 0.15s;
}
.todo-item:hover {
  background: #f9f9f9;
}
.todo-item.completed .todo-title span:first-child {
  text-decoration: line-through;
  color: #aaa;
}
.todo-item input[type='checkbox'] {
  margin-top: 0.3rem;
  width: 18px;
  height: 18px;
  cursor: pointer;
  flex-shrink: 0;
}
.todo-item input[type='checkbox']:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.todo-content {
  flex: 1;
  min-width: 0;
}
.todo-title {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 1rem;
  color: #333;
}
.priority-badge {
  font-size: 0.7rem;
  padding: 0.1rem 0.4rem;
  border-radius: 3px;
  font-weight: 600;
  flex-shrink: 0;
}
.todo-desc {
  margin: 0.25rem 0 0 0;
  font-size: 0.85rem;
  color: #888;
}
.todo-actions {
  display: flex;
  gap: 0.3rem;
  flex-shrink: 0;
}
.btn-icon {
  background: none;
  border: 1px solid #ddd;
  border-radius: 4px;
  cursor: pointer;
  padding: 0.3rem 0.5rem;
  font-size: 0.85rem;
  color: #666;
}
.btn-icon:hover {
  background: #f0f0f0;
}
.btn-danger:hover {
  background: #fde8e8;
  color: #e74c3c;
  border-color: #e74c3c;
}
</style>
