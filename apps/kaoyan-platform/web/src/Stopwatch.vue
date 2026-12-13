<script setup lang="ts">
import {Timer,Pause} from 'lucide-vue-next'
import {clock} from './study'
defineProps<{label:string,seconds?:number,running:boolean,readonly:boolean}>()
defineEmits<{toggle:[]}>()
</script>
<template>
<button v-if="!readonly||seconds!==undefined" class="study-watch" :disabled="readonly" :aria-pressed="running"
 :title="label+(readonly?'用时':running?'暂停计时':seconds?'继续计时':'开始计时')"
 :aria-label="label+(readonly?'用时':running?'暂停计时':seconds?'继续计时':'开始计时')" @click="$emit('toggle')">
<Pause v-if="running"/><Timer v-else/>{{seconds!==undefined?clock(seconds).replace(/^00:/,''):''}}
</button>
</template>
<style>
.study .question .qtop{flex-wrap:wrap}
.study .study-watch.study-watch{display:inline-flex;align-items:center;gap:4px;width:auto;min-width:28px;padding:4px 6px;color:var(--muted);font-size:12px;font-weight:550;font-variant-numeric:tabular-nums;white-space:nowrap}
.study .study-watch svg{width:16px;height:16px}
.study .study-watch[aria-pressed=true]{background:var(--pale);color:var(--focus)}
.study .study-watch:disabled{opacity:1}
.study .english-material .part-watch{float:right;margin-left:6px}
.study .english-material .part-watch+h3{margin-top:0}
.study .rail .matrix button:has(small){flex-direction:column;gap:1px;padding:3px 0}
.study .matrix small{font-size:10px;font-variant-numeric:tabular-nums}
.timed-list{max-height:145px;overflow:auto;flex:none;border-top:1px solid var(--edge);padding-top:6px}
.timed-list>div{display:flex;align-items:center;justify-content:space-between;gap:4px}
.study .timed-list button{padding:4px;font-size:13px;min-height:30px}
.study .rail .matrix{min-height:60px}
.study .rail:has(.timed-list){gap:10px}
.study .rail:has(.timed-list) .matrix{gap:5px}
.study .rail:has(.timed-list) .matrix button{min-height:31px}
.study .rail:has(.timed-list) .matrix button:has(small){min-height:39px}
@media(max-height:690px){.timed-list{max-height:75px}.study .rail{overflow:auto}}
</style>
