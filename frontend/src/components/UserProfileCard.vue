<script setup lang="ts">
/**
 * 成员资料卡：头像、昵称、@用户名、角色，以及「我」标记
 * 只用于悬浮/点击展示，不承载编辑功能
 */
import UserAvatar from './UserAvatar.vue'
import { ROLE_LABELS, type ProjectRole } from '../api/projects'

const props = withDefaults(
  defineProps<{
    member: {
      user_id: number
      username: string
      nickname?: string | null
      avatar_url?: string | null
      role: ProjectRole
      is_owner?: boolean
      joined_at?: string | null
    }
    self?: boolean
  }>(),
  { self: false },
)

function displayName(): string {
  return props.member.nickname?.trim() || props.member.username
}

function joinedText(): string {
  const raw = props.member.joined_at
  if (!raw) return ''
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(
    date.getDate(),
  ).padStart(2, '0')} 加入`
}
</script>

<template>
  <div class="profile-card-body">
    <div class="profile-head">
      <UserAvatar
        :name="member.nickname || member.username"
        :src="member.avatar_url"
        :user-id="member.user_id"
        :size="46"
        :ring="false"
      />
      <div class="profile-name-wrap">
        <div class="profile-name" :title="displayName()">
          {{ displayName() }}
          <span v-if="self" class="self-tag">我</span>
        </div>
        <div class="profile-username">@{{ member.username }}</div>
      </div>
    </div>
    <div class="profile-meta">
      <span class="role-tag" :class="`role-${member.role}`">
        {{ ROLE_LABELS[member.role] }}
      </span>
      <span v-if="joinedText()" class="joined">{{ joinedText() }}</span>
    </div>
  </div>
</template>

<style scoped>
.profile-card-body {
  padding: 0.85rem 0.9rem;
  min-width: 200px;
}
.profile-head {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}
.profile-name-wrap {
  min-width: 0;
}
.profile-name {
  font-size: 0.95rem;
  font-weight: 600;
  color: #2c3e50;
  line-height: 1.25;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 150px;
}
.profile-username {
  font-size: 0.78rem;
  color: #939cab;
  margin-top: 0.1rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 150px;
}
.profile-meta {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.7rem;
  padding-top: 0.6rem;
  border-top: 1px solid #f0f2f5;
}
.role-tag {
  display: inline-flex;
  align-items: center;
  font-size: 0.72rem;
  padding: 0.08rem 0.4rem;
  border-radius: 999px;
  background: #f1f4f8;
  color: #5b6b7f;
}
.role-tag.role-owner {
  background: #fdf0e3;
  color: #b4661f;
}
.role-tag.role-admin {
  background: #eaf1fd;
  color: #2f6fbf;
}
.role-tag.role-editor {
  background: #e9f6ef;
  color: #2f8a5b;
}
.role-tag.role-viewer {
  background: #f2f3f5;
  color: #7a8494;
}
.joined {
  font-size: 0.72rem;
  color: #a3acb9;
}
.self-tag {
  margin-left: 0.25rem;
  font-size: 0.68rem;
  color: #4a90d9;
  background: #eef5fd;
  border-radius: 999px;
  padding: 0.02rem 0.32rem;
  font-weight: 500;
  vertical-align: middle;
}
</style>
