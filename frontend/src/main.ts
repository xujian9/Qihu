import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/message/style/css'
import App from './App.vue'
import { makeRouter } from './router'
import './styles/tokens.css'
import './styles/base.css'

const pinia = createPinia()
createApp(App).use(pinia).use(makeRouter(pinia)).mount('#app')
