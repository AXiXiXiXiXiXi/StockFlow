import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useListing } from './listing'
import { orderLink, orderListPath, orderListQuery, readOrderList } from './orderNavigation'
import type { OrderFilters, OrderList } from './orderNavigation'
import { can } from './session'

export function useOrderListing<T>(list: OrderList) {
  const route = useRoute()
  const router = useRouter()
  const path = orderListPath(list)
  const { rows, page: fetchedPage, pageSize, total, error, loading, load } = useListing<T>(path)
  const applied = computed(() => {
    const state = readOrderList(list, route.query)
    if (state.filters.kind && !can(state.filters.kind + ':read')) state.filters.kind = ''
    return state
  })
  const filters = ref({ ...applied.value.filters })
  const lastPage = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
  const page = computed(() => Math.min(fetchedPage.value, lastPage.value))
  let loadSequence = 0

  function listLocation(criteria: OrderFilters, number: number) {
    return { path, query: orderListQuery(list, criteria, number) }
  }

  async function refresh() {
    const sequence = ++loadSequence
    const state = applied.value
    fetchedPage.value = state.page
    await load(orderListQuery(list, state.filters, 1))
    if (sequence !== loadSequence || route.name !== list || applied.value !== state || error.value) return
    if (state.page > lastPage.value) {
      await router.replace(listLocation(state.filters, lastPage.value))
    }
  }

  function search() {
    const target = listLocation(filters.value, 1)
    if (router.resolve(target).fullPath === route.fullPath) return refresh()
    return router.replace(target)
  }

  function changePage(number: number) {
    if (loading.value || number === applied.value.page) return
    return router.replace(listLocation(applied.value.filters, number))
  }

  function openFromList(target: string) {
    return orderLink(target, list, orderListQuery(list, applied.value.filters, applied.value.page))
  }

  watch(() => route.name === list ? route.query : null, (query) => {
    if (!query) return
    filters.value = { ...applied.value.filters }
    void refresh()
  }, { immediate: true })

  return { filters, rows, page, pageSize, total, error, loading, refresh, search, changePage, openFromList }
}
