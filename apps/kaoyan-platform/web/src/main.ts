import {renewReader} from './session'
import {createApp} from 'vue'
import App from './App.vue'
import './style.css'
createApp(App).mount('#app')
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js')
import {installLens} from './lens'; installLens()

// Keep long reading sessions valid without remounting the reader or touching progress.
function refreshReader(){
 if(!document.hidden)void renewReader().catch(()=>{})
}
setInterval(refreshReader, 5*60*1000)
document.addEventListener('visibilitychange',refreshReader)
window.addEventListener('online',refreshReader)
