import client from './client'

export interface Workspace {
  id: number
  name: string
  sort_order: number
  created_at: string
  owner_id: number
}

export function listWorkspaces() {
  return client.get<Workspace[]>('/workspaces/')
}

export function createWorkspace(name: string) {
  return client.post<Workspace>('/workspaces/', { name })
}

export function updateWorkspace(id: number, name: string) {
  return client.patch<Workspace>(`/workspaces/${id}`, { name })
}

export function deleteWorkspace(id: number) {
  return client.delete(`/workspaces/${id}`)
}

export function reorderWorkspaces(orderedIds: number[]) {
  return client.post<Workspace[]>('/workspaces/reorder', { ordered_ids: orderedIds })
}
