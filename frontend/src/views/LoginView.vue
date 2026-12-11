<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Box } from '@element-plus/icons-vue'
import { errorMessage } from '../api'
import { signIn } from '../session'

const route = useRoute()
const router = useRouter()
const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请输入账号和密码'
    return
  }
  busy.value = true
  try {
    await signIn(username.value, password.value)
    password.value = ''
    const next = route.query.next
    await router.replace(typeof next === 'string' && next.startsWith('/') && !next.startsWith('//') ? next : '/')
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login-layout">
    <div class="login-frame">
      <section class="login-brand">
        <span class="brand-mark"><Box aria-hidden="true" /></span>
        <div><div class="login-wordmark">StockFlow</div><p>门店进销存工作台</p></div>
        <div class="login-art" aria-hidden="true">
          <div class="art-crate">
            <span class="art-label art-label--long"></span>
            <span class="art-label"></span>
          </div>
          <div class="art-crate art-crate--back"></div>
        </div>
      </section>
      <section class="login-form">
        <h1>登录工作台</h1>
        <p>请使用门店为你分配的员工账号。</p>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert" />
        <el-form label-position="top" @submit.prevent="submit">
          <el-form-item label="登录账号">
            <el-input v-model="username" placeholder="输入账号" autocomplete="username" maxlength="64" autofocus />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="password" type="password" placeholder="输入密码" autocomplete="current-password" show-password />
          </el-form-item>
          <el-button class="login-submit" type="primary" native-type="submit" :loading="busy">
            登录 <ArrowRight class="inline-icon" aria-hidden="true" />
          </el-button>
        </el-form>
      </section>
    </div>
  </main>
</template>
