import client from './client'

export interface Todo {
  id: number
  title: string
  description: string | null
  completed: boolean
  priority: number
  sort_order: number
  created_at: string
  owner_id: number
}

export interface TodoCreate {
  title: string
  description?: string | null
  priority?: number
}

export interface TodoUpdate {
  title?: string
  description?: string | null
  completed?: boolean
  priority?: number
}

export interface ListParams {
  completed?: boolean | null
  priority?: number | null
  skip?: number
  limit?: number
}

export function listTodos(params: ListParams = {}) {
  const query: Record<string, string> = {}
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

export function reorderTodos(orderedIds: number[]) {
  return client.post<Todo[]>('/todos/reorder', { ordered_ids: orderedIds })
}
