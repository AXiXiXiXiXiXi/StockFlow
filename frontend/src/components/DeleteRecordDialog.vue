<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ApiError, api, errorMessage } from '../api'

const props = defineProps<{ endpoint: string; kind: string }>()
const emit = defineEmits<{ deleted: [] }>()
const target = defineModel<{ id: number; name: string } | null>({ required: true })
const busy = ref(false)
const error = ref('')
const visible = computed({
  get: () => target.value !== null,
  set: (open) => { if (!open && !busy.value) target.value = null },
})

watch(target, () => { error.value = '' })

async function remove() {
  const record = target.value
  if (!record || busy.value) return
  busy.value = true
  error.value = ''
  try {
    await api(`${props.endpoint}/${record.id}`, { method: 'DELETE' })
  } catch (failure) {
    if (!(failure instanceof ApiError && failure.code === 'NOT_FOUND')) {
      error.value = errorMessage(failure)
      return
    }
  } finally {
    busy.value = false
  }
  target.value = null
  emit('deleted')
}
</script>

<template>
  <el-dialog v-model="visible" :title="'删除' + kind" width="min(420px, 94vw)"
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert" />
    <p class="delete-dialog-message">确定删除 <strong>{{ target?.name }}</strong>？此操作无法撤销。</p>
    <template #footer>
      <el-button :disabled="busy" @click="visible = false">取消</el-button>
      <el-button type="danger" :loading="busy" @click="remove">确认删除</el-button>
    </template>
  </el-dialog>
</template>
