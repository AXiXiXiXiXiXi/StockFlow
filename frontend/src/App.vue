<script setup lang="ts">
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useRoute } from 'vue-router'
import Workspace from './components/Workspace.vue'

const route = useRoute()
</script>

<template>
  <el-config-provider :locale="zhCn" :dialog="{ transition: 'dialog' }">
    <RouterView v-if="route.meta.public" :key="String(route.name)" />
    <Workspace v-else-if="route.matched.length">
      <RouterView v-slot="{ Component, route: page }">
        <Transition name="order-form" mode="out-in" appear>
          <div :key="String(page.name ?? page.path)" :class="{ 'order-create-page': page.meta.createOrder }">
            <component :is="Component" />
          </div>
        </Transition>
      </RouterView>
    </Workspace>
  </el-config-provider>
</template>
