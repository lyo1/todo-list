import client from './client'

export interface Project {
  id: number
  name: string
  description: string | null
  cover: string | null
  sort_order: number
  created_at: string
  workspace_id: number
}

export interface UploadResult {
  filename: string
  url: string
}

export function listProjects(workspaceId: number) {
  return client.get<Project[]>('/projects/', { params: { workspace_id: workspaceId } })
}

export function getProject(id: number) {
  return client.get<Project>(`/projects/${id}`)
}

export function createProject(
  name: string,
  workspaceId: number,
  opts: { description?: string | null; cover?: string | null } = {},
) {
  return client.post<Project>('/projects/', { name, workspace_id: workspaceId, ...opts })
}

export function updateProject(
  id: number,
  name: string,
  opts: { description?: string | null; cover?: string | null } = {},
) {
  return client.patch<Project>(`/projects/${id}`, { name, ...opts })
}

export function uploadCover(file: File) {
  const form = new FormData()
  form.append('file', file)
  return client.post<UploadResult>('/uploads/', form)
}

export function deleteProject(id: number) {
  return client.delete(`/projects/${id}`)
}

export function reorderProjects(orderedIds: number[]) {
  return client.post<Project[]>('/projects/reorder', { ordered_ids: orderedIds })
}
