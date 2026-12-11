<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { Delete, Edit, Plus, Search } from '@element-plus/icons-vue'
import { api, errorMessage } from '../api'
import { useListing } from '../listing'
import { session } from '../session'
import DeleteRecordDialog from '../components/DeleteRecordDialog.vue'
import PageHeading from '../components/PageHeading.vue'
import type { Account, Role, RoleCode } from '../types'

const { rows, page, pageSize, total, error, loading, load } = useListing<Account>('/users')
const keyword = ref('')
const roles = ref<Role[]>([])
const formError = ref('')
const feedback = ref('')
const editing = ref<Account | null>(null)
const dialog = ref(false)
const saving = ref(false)
const deleting = ref<{ id: number; name: string } | null>(null)
const emptyDraft = () => ({
  username: '', display_name: '', password: '', active: true,
  role_codes: [] as RoleCode[], primary_role_code: undefined as RoleCode | undefined,
})
const draft = ref(emptyDraft())

watch(() => draft.value.role_codes, (codes) => {
  if (!draft.value.primary_role_code || !codes.includes(draft.value.primary_role_code)) {
    draft.value.primary_role_code = codes[0]
  }
})

function refresh() {
  return load({ q: keyword.value })
}
function search() {
  page.value = 1
  void refresh()
}

function afterDelete() {
  page.value = Math.min(page.value, Math.max(1, Math.ceil((total.value - 1) / pageSize)))
  feedback.value = '员工账号已删除'
  void refresh()
}

async function openEditor(row?: Account) {
  formError.value = ''
  editing.value = row ?? null
  draft.value = row ? {
    username: row.username, display_name: row.display_name, password: '', active: row.active,
    role_codes: row.roles.map((role) => role.code), primary_role_code: row.primary_role_code,
  } : emptyDraft()
  dialog.value = true
  try {
    roles.value = await api<Role[]>('/roles')
  } catch (failure) {
    formError.value = errorMessage(failure)
  }
}

async function save() {
  if (saving.value) return
  formError.value = ''
  const values = draft.value
  if (!values.display_name.trim() || !values.primary_role_code || (!editing.value && !values.username.trim())) {
    formError.value = '请填写员工姓名、登录账号和岗位角色'
    return
  }
  if ((!editing.value || values.password) && values.password.length < 12) {
    formError.value = '密码至少需要 12 个字符'
    return
  }
  const { username, password, ...other } = values
  saving.value = true
  try {
    if (editing.value) {
      await api('/users/' + editing.value.id, { method: 'PUT', body: { ...other, password: password || null } })
    } else {
      await api('/users', { method: 'POST', body: { ...other, username, password } })
    }
    draft.value.password = ''
    feedback.value = '员工账号已保存'
    dialog.value = false
    await refresh()
  } catch (failure) {
    formError.value = errorMessage(failure)
  } finally {
    saving.value = false
  }
}
onMounted(refresh)
</script>

<template>
  <PageHeading title="用户与角色" summary="管理员工账号、启用状态和固定岗位角色。">
    <template #actions><el-button type="primary" :icon="Plus" @click="openEditor()">新增员工</el-button></template>
  </PageHeading>
  <el-alert v-if="feedback" :title="feedback" type="success" show-icon class="block-alert" @close="feedback = ''" />
  <section class="panel">
    <form class="toolbar" @submit.prevent="search">
      <el-input v-model="keyword" :prefix-icon="Search" placeholder="按姓名或账号搜索" aria-label="搜索员工" clearable @clear="search" />
      <el-button native-type="submit">查询</el-button>
    </form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <el-table v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" row-key="id" class="data-table" empty-text="暂无员工记录">
      <el-table-column prop="display_name" label="员工姓名" min-width="145" />
      <el-table-column prop="username" label="登录账号" min-width="130" />
      <el-table-column label="已分配角色" min-width="160">
        <template #default="{ row }">{{ row.roles.map((role: Role) => role.name).join('、') }}</template>
      </el-table-column>
      <el-table-column label="主要岗位" min-width="95">
        <template #default="{ row }">{{ row.roles.find((role: Role) => role.code === row.primary_role_code)?.name }}</template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }"><span class="status" :class="row.active ? 'status-active' : ''">{{ row.active ? '启用' : '停用' }}</span></template>
      </el-table-column>
      <el-table-column label="操作" width="184" align="center">
        <template #default="{ row }">
          <div class="table-row-actions">
            <el-button text type="primary" :icon="Edit" @click="openEditor(row)">编辑</el-button>
            <el-button text type="danger" :icon="Delete" :disabled="row.id === session?.user.id"
              :title="row.id === session?.user.id ? '不能删除当前登录的账号' : undefined"
              @click="deleting = { id: row.id, name: row.display_name + '（' + row.username + '）' }">删除</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5" layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>
  <DeleteRecordDialog v-model="deleting" endpoint="/users" kind="员工账号" @deleted="afterDelete" />
  <el-dialog v-model="dialog" :title="editing ? '编辑员工' : '新增员工'" width="min(510px, 94vw)"
    :close-on-click-modal="false" :show-close="!saving" @closed="draft.password = ''">
    <el-alert v-if="formError" :title="formError" type="error" show-icon :closable="false" class="block-alert" />
    <el-form label-position="top" @submit.prevent="save">
      <el-form-item label="登录账号" required><el-input v-model="draft.username" :disabled="Boolean(editing)" maxlength="64" autocomplete="off" /></el-form-item>
      <el-form-item label="员工姓名" required><el-input v-model="draft.display_name" maxlength="80" /></el-form-item>
      <el-form-item :label="editing ? '重设密码' : '初始密码'" :required="!editing">
        <el-input v-model="draft.password" type="password" show-password autocomplete="new-password" maxlength="128"
          :placeholder="editing ? '留空则保留原密码' : '至少 12 个字符'" />
      </el-form-item>
      <el-form-item label="岗位角色" required>
        <el-checkbox-group v-model="draft.role_codes">
          <el-checkbox v-for="role in roles" :key="role.code" :value="role.code">{{ role.name }}</el-checkbox>
        </el-checkbox-group>
      </el-form-item>
      <el-form-item label="主要岗位" required>
        <el-select v-model="draft.primary_role_code" placeholder="选择默认进入的岗位">
          <el-option v-for="role in roles.filter((item) => draft.role_codes.includes(item.code))"
            :key="role.code" :value="role.code" :label="role.name" />
        </el-select>
      </el-form-item>
      <el-form-item label="启用"><el-switch v-model="draft.active" /></el-form-item>
      <div class="dialog-actions">
        <el-button :disabled="saving" @click="dialog = false">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="saving">保存</el-button>
      </div>
    </el-form>
  </el-dialog>
</template>
