import { createApp } from 'vue'
import App from './App.vue'

const root = document.getElementById('webdavbackup-settings')
if (root) {
  createApp(App).mount(root)
}
