<script setup lang="ts">
import { ElEmpty } from 'element-plus'
import PageHeading from '../components/PageHeading.vue'
defineProps<{ forbidden?: boolean }>()
</script>

<template>
  <PageHeading :title="forbidden ? '访问受限' : '页面不存在'" />
  <section class="panel">
    <ElEmpty :description="forbidden ? '当前岗位没有此页面的访问权限' : '请检查地址或返回工作台'">
      <RouterLink to="/" class="action-link">返回工作台</RouterLink>
    </ElEmpty>
  </section>
</template>
