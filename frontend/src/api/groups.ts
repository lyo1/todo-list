import client from './client'

export interface Group {
  id: number
  name: string
  sort_order: number
  created_at: string
  owner_id: number
}

export function listGroups() {
  return client.get<Group[]>('/groups/')
}

export function createGroup(name: string) {
  return client.post<Group>('/groups/', { name })
}

export function updateGroup(id: number, name: string) {
  return client.patch<Group>(`/groups/${id}`, { name })
}

export function deleteGroup(id: number) {
  return client.delete(`/groups/${id}`)
}

export function reorderGroups(orderedIds: number[]) {
  return client.post<Group[]>('/groups/reorder', { ordered_ids: orderedIds })
}
