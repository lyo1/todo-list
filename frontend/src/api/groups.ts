import client from './client'

export interface Group {
  id: number
  name: string
  sort_order: number
  created_at: string
  owner_id: number
  project_id: number | null
}

export function listGroups(projectId: number) {
  return client.get<Group[]>('/groups/', { params: { project_id: projectId } })
}

export function createGroup(name: string, projectId: number) {
  return client.post<Group>('/groups/', { name, project_id: projectId })
}

export function updateGroup(id: number, name: string) {
  return client.patch<Group>(`/groups/${id}`, { name })
}

export function deleteGroup(id: number) {
  return client.delete(`/groups/${id}`)
}

export function reorderGroups(projectId: number, orderedIds: number[]) {
  return client.post<Group[]>('/groups/reorder', {
    project_id: projectId,
    ordered_ids: orderedIds,
  })
}
