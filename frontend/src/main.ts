import { createApp } from 'vue'
import {
  ElAlert, ElButton, ElCheckbox, ElCheckboxGroup, ElConfigProvider, ElDialog,
  ElForm, ElFormItem, ElInput, ElInputNumber, ElOption, ElPagination,
  ElSelect, ElSwitch, ElTable, ElTableColumn, vLoading,
} from 'element-plus'
import 'element-plus/dist/index.css'
import './style.css'
import './motion.css'
import App from './App.vue'
import { router } from './router'
import { expireSession } from './session'

const app = createApp(App)
for (const component of [
  ElAlert, ElButton, ElCheckbox, ElCheckboxGroup, ElConfigProvider, ElDialog,
  ElForm, ElFormItem, ElInput, ElInputNumber, ElOption, ElPagination,
  ElSelect, ElSwitch, ElTable, ElTableColumn,
]) app.use(component)
app.directive('loading', vLoading)
app.use(router)
window.addEventListener('stockflow:session-ended', () => {
  expireSession()
  if (router.currentRoute.value.name !== 'login') void router.replace({ name: 'login' })
})
app.mount('#app')
