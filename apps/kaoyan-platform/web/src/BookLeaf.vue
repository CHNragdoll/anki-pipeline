<script setup lang="ts">
import {request} from './session'
import {nextTick,ref,onMounted,onBeforeUnmount} from 'vue'
const emit=defineEmits<{ready:[]}>()
const props=defineProps<{volume:string,n:number,zoom:number}>()
const math=props.volume==='math'
const flow=math?(props.n>=2&&props.n<=193||props.n===205||props.n>=216&&props.n<=239):props.volume==='politics'&&props.n>=2&&props.n<=698
const markup=ref(''),failed=ref(false),attempt=ref(0)
const controller=new AbortController()
async function load(){
 failed.value=false
 attempt.value++
 if(!flow)return
 try{
  const r=await request((math?'/api/political/math/':'/api/political/')+props.n,{signal:controller.signal})
  if(!r.ok)throw Error()
  markup.value=await r.text();await nextTick();emit('ready')
 }catch{if(!controller.signal.aborted)failed.value=true}
}
onMounted(load)
onBeforeUnmount(()=>controller.abort())
</script>
<template>
<div v-if="failed" class="placeholder">第 {{n}} 页加载失败 <button @click="load">重试</button></div>
<div v-else-if="flow&&markup" class="political-flow" :class="{calculus:math,fitFigures:zoom<=100}" :style="{'--factor':zoom/100}" v-html="markup"></div>
<div v-else-if="flow" class="placeholder">正在排版第 {{n}} 页…</div>
<img v-else :key="attempt" :src="'/api/svg/notes-'+volume+'/2027/'+n" :alt="'第 '+n+' 页'" :style="{width:'min('+zoom+'%, '+zoom*8.5+'px)'}" @load="emit('ready')" @error="failed=true">
</template>
<style scoped>
.placeholder{height:var(--estimate);display:grid;place-content:center;color:var(--muted)}
img{display:block;margin:auto;max-width:none;background:white;aspect-ratio:auto 1/1.414}
</style>

<style>
.political-flow.calculus .math-run{margin:.55em 0;line-height:1.94;overflow-wrap:normal}
.political-flow.calculus .math-run svg{display:inline-block;max-width:100%;height:auto;overflow:visible}
.calculus .math-figure{overflow-x:auto;overflow-y:hidden;text-align:center;padding-block:4px}
.political-flow.calculus .math-figure svg{display:block;margin:auto!important;max-width:none;vertical-align:middle!important}
.dark .calculus .math-run{filter:invert(1) hue-rotate(180deg)}
</style>

<style>
@media(min-width:800px){.political-flow.calculus.fitFigures .math-figure svg{max-width:100%}}
.calculus .math-figure{scrollbar-width:thin}
</style>