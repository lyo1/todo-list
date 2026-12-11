import client from './client'

/** 项目内的协作角色，权限从低到高 */
export type ProjectRole = 'viewer' | 'editor' | 'admin' | 'owner'

export const ROLE_LABELS: Record<ProjectRole, string> = {
  viewer: '只读',
  editor: '读写',
  admin: '管理员',
  owner: '所有者',
}

export const ROLE_DESCRIPTIONS: Record<ProjectRole, string> = {
  viewer: '只能查看项目内容',
  editor: '可新建和编辑待办，只能删除自己创建的待办',
  admin: '可管理成员、删除任意待办和分组、编辑项目信息',
  owner: '全部权限，可删除项目、转让所有权',
}

export interface MemberBrief {
  user_id: number
  username: string
  nickname: string | null
  avatar_url: string | null
  role: ProjectRole
  is_owner: boolean
}

export interface Project {
  id: number
  name: string
  description: string | null
  cover: string | null
  sort_order: number
  created_at: string
  workspace_id: number
  owner_id: number | null
  /** 当前登录用户在该项目中的角色 */
  role: ProjectRole | null
  member_count: number
  /** 项目卡上的头像预览，最多 4 个 */
  member_preview: MemberBrief[]
  /** 任务总数 / 未完成数 */
  todo_total: number
  todo_pending: number
}

export interface ProjectMember {
  user_id: number
  username: string
  nickname: string | null
  avatar_url: string | null
  email: string
  role: ProjectRole
  joined_at: string
  is_owner: boolean
}

/** 单个分组的任务统计，group_id 为 null 表示「未分组」 */
export interface GroupTaskStats {
  group_id: number | null
  total: number
  pending: number
}

export interface ProjectStats {
  total: number
  pending: number
  completed: number
  groups: GroupTaskStats[]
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

/** 新建项目时可一并邀请参与人员（按用户名或注册邮箱匹配已有用户） */
export interface ProjectMemberInput {
  username: string
  role: Exclude<ProjectRole, 'owner'>
}

export function createProject(
  name: string,
  workspaceId: number,
  opts: {
    description?: string | null
    cover?: string | null
    members?: ProjectMemberInput[]
  } = {},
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

/**
 * 项目拖拽排序：不传 workspaceId 表示在工作区内重排；
 * 传 workspaceId 表示把这些项目移动到该工作区（跨工作区拖拽），并按数组顺序排列
 */
export function reorderProjects(orderedIds: number[], workspaceId?: number) {
  return client.post<Project[]>('/projects/reorder', {
    ordered_ids: orderedIds,
    workspace_id: workspaceId ?? null,
  })
}

/** 别人邀请我协作的项目 */
export function listSharedProjects() {
  return client.get<Project[]>('/projects/shared')
}

/** 项目任务统计：不受列表筛选与分页影响 */
export function getProjectStats(projectId: number) {
  return client.get<ProjectStats>(`/projects/${projectId}/stats`)
}

export function listProjectMembers(projectId: number) {
  return client.get<ProjectMember[]>(`/projects/${projectId}/members`)
}

export function addProjectMember(
  projectId: number,
  username: string,
  role: Exclude<ProjectRole, 'owner'>,
) {
  return client.post<ProjectMember>(`/projects/${projectId}/members`, { username, role })
}

export function updateProjectMemberRole(
  projectId: number,
  userId: number,
  role: Exclude<ProjectRole, 'owner'>,
) {
  return client.patch<ProjectMember>(`/projects/${projectId}/members/${userId}`, { role })
}

export function removeProjectMember(projectId: number, userId: number) {
  return client.delete(`/projects/${projectId}/members/${userId}`)
}

export function transferProject(projectId: number, userId: number) {
  return client.post<ProjectMember[]>(`/projects/${projectId}/transfer`, { user_id: userId })
}
