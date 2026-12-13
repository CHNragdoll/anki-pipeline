<script setup lang="ts">
import {computed,ref} from 'vue'
import {ChevronLeft,ChevronRight,Maximize2,ZoomIn,ZoomOut} from 'lucide-vue-next'
import {api} from './study'
import {titles,type Library} from './library'
const props=defineProps<{book:Library[string],position?:number}>()
const emit=defineEmits<{saved:[page:number]}>()
const first=props.book.toc.find(([l,t])=>l===1&&t==='马克思主义基本原理')?.[2]||1
const page=ref(props.position && props.position<=props.book.total?props.position:first)
const zoom=ref(false),failed=ref(false),loading=ref(true),savingError=ref(false)
const chapter=computed(()=>props.book.toc.filter(([l,,p])=>l===1&&p<=page.value).at(-1)?.[1]||'封面')
let changed=false
let pending=Promise.resolve()
function turn(n:number){
 if(n<1||n>props.book.total)return
 changed=true;page.value=n;loading.value=true;failed.value=false
}
function loaded(n:number){
 if(n!==page.value)return
 loading.value=false
 if(!changed)return
 changed=false
 pending=pending.then(async()=>{
  try{await api('state/notes-politics/2027/'+n,null);emit('saved',n);savingError.value=false}
  catch{savingError.value=true}
 })
}
</script>
<template>
<div class="politics-view">
 <div class="book-heading"><b>{{titles.politics}}</b><a :href="'#book/politics/'+page"><Maximize2/>展开阅读</a></div>
 <div class="paper-tools">
  <span :title="chapter">{{chapter}}</span>
  <button aria-label="政治上一页" :disabled="page===1" @click="turn(page-1)"><ChevronLeft/></button>
  <select aria-label="政治页码" :value="page" @change="turn(Number(($event.target as HTMLSelectElement).value))">
   <option v-for="p in book.total" :key="p" :value="p">{{p}} / {{book.total}}</option>
  </select>
  <button aria-label="政治下一页" :disabled="page===book.total" @click="turn(page+1)"><ChevronRight/></button>
  <button :aria-label="zoom?'适应宽度':'放大正文'" @click="zoom=!zoom"><ZoomOut v-if="zoom"/><ZoomIn v-else/></button>
 </div>
 <div v-if="savingError" role="alert">阅读进度未保存</div>
 <div v-if="failed" role="alert">本页未加载 <button @click="turn(page)">重试</button></div>
 <div v-else :key="page" class="paper-page" :class="{zoom}" :aria-busy="loading">
  <span v-if="loading" role="status">正在读取第 {{page}} 页…</span>
  <img :src="'/api/svg/notes-politics/2027/'+page" :alt="'政治背诵笔记 第 '+page+' 页'" :data-page="page" @load="loaded(Number(($event.target as HTMLImageElement).dataset.page))" @error="failed=true">
 </div>
</div>
</template>
<style scoped>
.politics-view{margin-top:20px;min-width:0}
.book-heading,.book-heading a,.paper-tools{display:flex;align-items:center;gap:6px}
.book-heading{justify-content:space-between}
.book-heading b{font:750 21px var(--song)}
.book-heading a{color:var(--focus);font-size:14px}
.paper-tools{margin:6px 0;color:var(--muted);font-size:13px}
.paper-tools span{flex:1;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
.paper-tools button,.paper-tools select{padding:5px;font-size:13px}
.paper-tools select{background:var(--paper);color:var(--ink)}
.paper-page{position:relative;background:white;box-shadow:0 2px 12px #0001;overflow:auto;aspect-ratio:1/1.414}
.paper-page img{display:block;width:100%;max-width:none}
.paper-page.zoom img{width:175%}
.paper-page span{position:absolute;top:15%;width:100%;text-align:center;color:#545454}
@media(max-width:600px){.book-heading b{font-size:18px}.paper-tools{gap:2px}.paper-tools button{min-width:32px}}
</style>
