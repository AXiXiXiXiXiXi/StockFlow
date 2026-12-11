<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Box, Collection, DataLine, Document, EditPen, Grid, House, Menu, OfficeBuilding, Plus, SwitchButton, User, Warning } from '@element-plus/icons-vue'
import { errorMessage } from '../api'
import { can, session, signOut } from '../session'

const route = useRoute()
const router = useRouter()
const compactMedia = window.matchMedia('(max-width: 700px)')
const compact = ref(compactMedia.matches)
const menuOpen = ref(false)
const menuButton = ref<HTMLButtonElement | null>(null)
const sidebar = ref<HTMLElement | null>(null)
const signingOut = ref(false)
const logoutError = ref('')
const user = computed(() => session.value?.user)
const role = computed(() => user.value?.roles.find((item) => item.code === user.value?.primary_role_code)?.name)

const groups = [
  { name: '工作区', items: [
    { name: '工作台', to: '/', icon: House, permission: undefined },
    { name: '订单查询', to: '/orders', icon: Document, permission: undefined },
    { name: '经营分析', to: '/reports', icon: DataLine, permission: 'reports:read' },
  ] },
  { name: '业务资料', items: [
    { name: '商品管理', to: '/products', icon: Box, permission: 'products:read' },
    { name: '新品申请', to: '/product-requests', icon: Document, permission: 'product_requests:read' },
    { name: '商品分类', to: '/categories', icon: Collection, permission: 'products:read' },
    { name: '供应商', to: '/suppliers', icon: OfficeBuilding, permission: 'suppliers:read' },
  ] },
  { name: '采购', items: [
    { name: '采购订单', to: '/purchase/orders', icon: Document, permission: 'purchase:read' },
  ] },
  { name: '销售', items: [
    { name: '销售订单', to: '/sales/orders', icon: Document, permission: 'sales:read' },
  ] },
  { name: '库存', items: [
    { name: '库存余额', to: '/inventory', icon: Grid, permission: 'inventory:read' },
    { name: '库存预警', to: '/inventory/alerts', icon: Warning, permission: 'inventory:read' },
    { name: '库存流水', to: '/inventory/movements', icon: Document, permission: 'inventory:read' },
    { name: '期初录入', to: '/inventory/opening', icon: Plus, permission: 'inventory:opening' },
    { name: '库存调整', to: '/inventory/adjustments', icon: EditPen, permission: 'inventory:read' },
    { name: '内部领用与报损', to: '/inventory/internal-issues', icon: Document, permission: 'internal_issues:submit' },
  ] },
  { name: '系统', items: [
    { name: '用户与角色', to: '/users', icon: User, permission: 'users:manage' },
    { name: '操作日志', to: '/audit', icon: Document, permission: 'audit:read' },
  ] },
]
const navigation = computed(() => groups.map((group) => ({
  ...group, items: group.items.filter((item) => can(item.permission)),
})).filter((group) => group.items.length))

async function focusMenuButton() {
  await nextTick()
  if (!menuOpen.value) menuButton.value?.focus({ preventScroll: true })
}

function syncViewport(event: MediaQueryListEvent) {
  const sidebarHadFocus = sidebar.value?.contains(document.activeElement)
  compact.value = event.matches
  menuOpen.value = false
  if (compact.value && sidebarHadFocus) void focusMenuButton()
}

onMounted(() => compactMedia.addEventListener('change', syncViewport))
onBeforeUnmount(() => compactMedia.removeEventListener('change', syncViewport))

function closeMenu() {
  menuOpen.value = false
  return focusMenuButton()
}

async function toggleMenu() {
  if (menuOpen.value) return closeMenu()
  menuOpen.value = true
  await nextTick()
  if (menuOpen.value) {
    sidebar.value?.querySelector<HTMLAnchorElement>('nav a')?.focus({ preventScroll: true })
  }
}

function handleMenuEscape(event: KeyboardEvent) {
  if (!menuOpen.value || event.defaultPrevented) return
  event.preventDefault()
  void closeMenu()
}

function closeCurrentLink(event: MouseEvent, path: string) {
  if (menuOpen.value && route.fullPath === path && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
    void closeMenu()
  }
}

watch(() => route.fullPath, async () => {
  if (!menuOpen.value) return
  menuOpen.value = false
  await nextTick()
  if (!menuOpen.value) document.getElementById('workspace-content')?.focus({ preventScroll: true })
})

async function logout() {
  signingOut.value = true
  logoutError.value = ''
  try {
    await signOut()
    await router.replace({ name: 'login' })
  } catch (error) {
    logoutError.value = errorMessage(error)
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <div class="workspace" @keydown.esc="handleMenuEscape">
    <a class="skip-link" href="#workspace-content" :inert="menuOpen">跳到主要内容</a>
    <Transition name="sf-scrim">
      <button v-if="menuOpen" type="button" class="nav-scrim" aria-label="关闭导航" tabindex="-1" @click="closeMenu" />
    </Transition>
    <Transition name="sf-drawer">
      <aside v-show="!compact || menuOpen" id="workspace-navigation" ref="sidebar" class="sidebar" :inert="compact && !menuOpen">
        <RouterLink class="brand" to="/" @click="closeCurrentLink($event, '/')">
          <span class="brand-mark"><Box aria-hidden="true" /></span>
          <span><strong>StockFlow</strong><small>门店库存管理</small></span>
        </RouterLink>
        <nav aria-label="业务导航">
          <div v-for="group in navigation" :key="group.name" class="nav-group">
            <div class="nav-label">{{ group.name }}</div>
            <RouterLink v-for="item in group.items" :key="item.to" :to="item.to" class="nav-link"
              :class="{ 'nav-link-section': item.to.endsWith('/orders') && route.path.startsWith(item.to + '/') }"
              @click="closeCurrentLink($event, item.to)">
              <component :is="item.icon" aria-hidden="true" />
              <span>{{ item.name }}</span>
            </RouterLink>
          </div>
        </nav>
      </aside>
    </Transition>
    <div class="workspace-body" :inert="menuOpen">
      <header class="topbar">
        <div class="topbar-location">
          <button ref="menuButton" type="button" class="icon-button mobile-menu" aria-label="切换导航"
            aria-controls="workspace-navigation" :aria-expanded="menuOpen" @click="toggleMenu">
            <Menu aria-hidden="true" />
          </button>
          <span class="topbar-root">门店工作区</span><span class="topbar-slash">/</span>
          <span class="topbar-page">{{ route.meta.title }}</span>
        </div>
        <div v-if="user" class="topbar-account">
          <span class="user-mark">{{ user.display_name.slice(0, 1) }}</span>
          <div class="account-label"><strong>{{ user.display_name }}</strong><small>{{ role }}</small></div>
          <el-button text :icon="SwitchButton" :loading="signingOut" @click="logout">退出</el-button>
        </div>
      </header>
      <main id="workspace-content" class="main-content" tabindex="-1">
        <el-alert v-if="logoutError" :title="logoutError" type="error" show-icon class="block-alert" />
        <slot />
      </main>
    </div>
  </div>
</template>
