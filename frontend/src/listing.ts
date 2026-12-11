import { ref, shallowRef } from 'vue'
import { errorMessage, getPage } from './api'

export function useListing<T>(path: string) {
  const rows = shallowRef<T[]>([])
  const page = ref(1)
  const total = ref(0)
  const loading = ref(false)
  const error = ref('')
  const pageSize = 15
  let requestId = 0

  async function load(query: Record<string, string | number | boolean | null | undefined> = {}) {
    const currentRequest = ++requestId
    loading.value = true
    error.value = ''
    try {
      const result = await getPage<T>(path, { ...query, page: page.value, page_size: pageSize })
      if (currentRequest !== requestId) return
      rows.value = result.data
      total.value = result.pagination.total
    } catch (failure) {
      if (currentRequest === requestId) {
        rows.value = []
        total.value = 0
        error.value = errorMessage(failure)
      }
    } finally {
      if (currentRequest === requestId) loading.value = false
    }
  }
  return { rows, page, total, pageSize, loading, error, load }
}
