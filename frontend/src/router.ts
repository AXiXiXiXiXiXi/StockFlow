import { createRouter, createWebHistory } from 'vue-router'
import { can, restoreSession, session } from './session'

const catalog = () => import('./views/CatalogView.vue')
const inventory = () => import('./views/InventoryView.vue')

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('./views/LoginView.vue'), meta: { title: '登录', public: true } },
    { path: '/', name: 'home', component: () => import('./views/HomeView.vue'), meta: { title: '工作台' } },
    { path: '/reports', name: 'reports', component: () => import('./views/ReportsView.vue'), meta: { title: '经营分析', permission: 'reports:read' } },
    { path: '/orders', name: 'orders', component: () => import('./views/OrderQueryView.vue'), meta: { title: '订单查询' } },
    { path: '/products', name: 'products', component: catalog, props: { kind: 'products' }, meta: { title: '商品管理', permission: 'products:read' } },
    { path: '/product-requests', name: 'product-requests', component: () => import('./views/ProductRequestsView.vue'), meta: { title: '新品申请', permission: 'product_requests:read' } },
    { path: '/categories', name: 'categories', component: catalog, props: { kind: 'categories' }, meta: { title: '商品分类', permission: 'products:read' } },
    { path: '/suppliers', name: 'suppliers', component: catalog, props: { kind: 'suppliers' }, meta: { title: '供应商', permission: 'suppliers:read' } },
    { path: '/purchase/orders', name: 'purchase', component: () => import('./views/OrderListView.vue'), props: { kind: 'purchase' }, meta: { title: '采购订单', permission: 'purchase:read' } },
    { path: '/purchase/orders/new', name: 'purchase-new', component: () => import('./views/PurchaseOrderView.vue'), meta: { createOrder: true, title: '新建采购单', permission: 'purchase:write' } },
    { path: '/purchase/orders/:orderId(\\d+)', name: 'purchase-order', component: () => import('./views/PurchaseOrderView.vue'), meta: { title: '采购单详情', permission: 'purchase:read' } },
    { path: '/sales/orders', name: 'sales', component: () => import('./views/OrderListView.vue'), props: { kind: 'sales' }, meta: { title: '销售订单', permission: 'sales:read' } },
    { path: '/sales/orders/new', name: 'sales-new', component: () => import('./views/SalesOrderView.vue'), meta: { createOrder: true, title: '新建销售单', permission: 'sales:write' } },
    { path: '/sales/orders/:orderId(\\d+)', name: 'sales-order', component: () => import('./views/SalesOrderView.vue'), meta: { title: '销售单详情', permission: 'sales:read' } },
    { path: '/inventory', name: 'inventory', component: inventory, props: { mode: 'balances' }, meta: { title: '库存余额', permission: 'inventory:read' } },
    { path: '/inventory/alerts', name: 'stock-alerts', component: inventory, props: { mode: 'alerts' }, meta: { title: '库存预警', permission: 'inventory:read' } },
    { path: '/inventory/movements', name: 'movements', component: () => import('./views/InventoryMovementsView.vue'), meta: { title: '库存流水', permission: 'inventory:read' } },
    { path: '/inventory/opening', name: 'opening', component: () => import('./views/OpeningView.vue'), meta: { title: '期初录入', permission: 'inventory:opening' } },
    { path: '/inventory/adjustments', name: 'adjustments', component: () => import('./views/StockAdjustmentsView.vue'), meta: { title: '库存调整', permission: 'inventory:read' } },
    { path: '/inventory/internal-issues', name: 'internal-issues', component: () => import('./views/InternalIssuesView.vue'), meta: { title: '内部领用与报损', permission: 'internal_issues:submit' } },
    { path: '/users', name: 'users', component: () => import('./views/UsersView.vue'), meta: { title: '用户与角色', permission: 'users:manage' } },
    { path: '/audit', name: 'audit', component: () => import('./views/AuditView.vue'), meta: { title: '操作日志', permission: 'audit:read' } },
    { path: '/forbidden', name: 'forbidden', component: () => import('./views/AccessView.vue'), props: { forbidden: true }, meta: { title: '访问受限' } },
    { path: '/:pathMatch(.*)*', component: () => import('./views/AccessView.vue'), meta: { title: '页面不存在' } },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  try {
    await restoreSession()
  } catch {
    return to.name === 'login' ? true : { name: 'login', query: { next: to.fullPath } }
  }
  if (to.name === 'login' && session.value) return { name: 'home' }
  if (!to.meta.public && !session.value) return { name: 'login', query: { next: to.fullPath } }
  if (typeof to.meta.permission === 'string' && !can(to.meta.permission)) return { name: 'forbidden' }
})

router.afterEach((to) => {
  document.title = String(to.meta.title ?? '工作台') + ' · StockFlow'
})
