import client from './client'

export interface Todo {
  id: number
  title: string
  description: string | null
  completed: boolean
  priority: number
  /** 卡片自定义颜色（#RRGGBB），null 表示默认样式 */
  color: string | null
  sort_order: number
  created_at: string
  owner_id: number
  group_id: number | null
  project_id: number | null
}

export interface TodoCreate {
  title: string
  description?: string | null
  priority?: number
  color?: string | null
  group_id?: number | null
  project_id: number
}

export interface TodoUpdate {
  title?: string
  description?: string | null
  completed?: boolean
  priority?: number
  color?: string | null
  group_id?: number | null
}

export interface ListParams {
  project_id: number
  completed?: boolean | null
  priority?: number | null
  skip?: number
  limit?: number
}

export function listTodos(params: ListParams) {
  const query: Record<string, string> = {}
  query.project_id = String(params.project_id)
  if (params.completed !== undefined && params.completed !== null)
    query.completed = String(params.completed)
  if (params.priority !== undefined && params.priority !== null)
    query.priority = String(params.priority)
  if (params.skip !== undefined) query.skip = String(params.skip)
  if (params.limit !== undefined) query.limit = String(params.limit)
  return client.get<Todo[]>('/todos/', { params: query })
}

export function getTodo(id: number) {
  return client.get<Todo>(`/todos/${id}`)
}

export function createTodo(payload: TodoCreate) {
  return client.post<Todo>('/todos/', payload)
}

export function updateTodo(id: number, payload: TodoUpdate) {
  return client.patch<Todo>(`/todos/${id}`, payload)
}

export function deleteTodo(id: number) {
  return client.delete(`/todos/${id}`)
}

export function reorderTodos(projectId: number, groupId: number | null, orderedIds: number[]) {
  return client.post<Todo[]>('/todos/reorder', {
    project_id: projectId,
    group_id: groupId,
    ordered_ids: orderedIds,
  })
}
