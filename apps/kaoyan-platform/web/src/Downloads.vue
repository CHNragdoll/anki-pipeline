<script setup lang="ts">
import {ref,computed} from 'vue'
import {ArrowUpRight,Download,Search} from 'lucide-vue-next'
import {vNavLens} from "./navLens"
import files from './downloads.json'
const tabs=['真题与笔记','做题本','答题卡','英语词汇','真题卡包','客户端']
const selected=ref(tabs.find(t=>encodeURIComponent(t)===location.hash.split('/')[1])||tabs[0])
const query=ref('')
const sections=computed(()=>{
 const map=new Map<string,typeof files>()
 for(const file of files){
  if(query.value.trim()?!(file.subject+file.label+file.group+file.url.split('/').at(-1)).toLowerCase().includes(query.value.trim().toLowerCase()):file.group!==selected.value)continue
  if(!map.has(file.subject))map.set(file.subject,[])
  map.get(file.subject)!.push(file)
 }
 const order=['数学一','数学二','数学三','政治','英语一','英语二','计算机 408','管综 199','经综 396']
 const rank=(title:string)=>order.includes(title)?order.indexOf(title):order.length
 return new Map([...map].sort(([a],[b])=>rank(a)-rank(b)))
})
function select(t:string){
 selected.value=t;query.value=''
 history.replaceState(null,'','#downloads/'+t)
}
</script>
<template>
<div class="downloads">
<div class="dl-title"><h1>下载中心</h1><label><Search/><input type="search" placeholder="搜索科目、资料或客户端" v-model="query" aria-label="搜索下载"/></label></div>
<div class="categories lens-tabs" v-nav-lens><button v-for="t in tabs" :key="t" :aria-pressed="!query&&selected===t" @click="select(t)">{{t}}</button></div>
<div class="origin"><span>{{query?'搜索结果':selected==='客户端'?'Anki 官方安装包':selected==='英语词汇'||selected==='真题卡包'?'Anki 卡包 · 下载后用 Anki 导入':'PDF · 点击文件直接下载'}}</span>
<a target="_blank" rel="noopener" :href="selected==='客户端'?'https://apps.ankiweb.net/':'https://github.com/CHNragdoll/anki-pipeline/releases'">{{selected==='客户端'?'Anki 官网':'GitHub Releases'}} <ArrowUpRight/></a></div>
<div class="dl-section" v-for="[title,items] of sections" :key="title">
<div><h2>{{title}}</h2><a v-if="items[0].size&&title!=='英语红宝书'" target="_blank" rel="noopener" :href="items[0].url.split('/download/')[0]+'/tag/'+items[0].url.split('/')[7]">发行页 ↗</a></div>
<div class="downloads-list">
<div v-for="f in items" :key="f.url">
<a :href="f.url" target="_blank" rel="noopener" :title="f.url.split('/').at(-1)"><Download/>{{f.label}}<small v-if="f.size">{{(f.size/1048576).toFixed(1)}} MB</small></a>
<a v-if="title==='英语红宝书'" :href="f.url.split('/download/')[0]+'/tag/'+f.url.split('/')[7]" target="_blank" rel="noopener">发行页 ↗</a>
</div></div></div>
<p v-if="!sections.size">没有找到相关下载，试试输入「数学一」或「红宝书」。</p>
</div>
</template>
<style scoped>
.dl-title,.origin,.categories,.dl-title label,.downloads a,.downloads-list{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.dl-title,.origin{justify-content:space-between}
.dl-title h1,.dl-section h2{margin:0;font-family:var(--song)}
.dl-title label{background:var(--paper);padding:9px 16px;border-radius:24px;color:var(--muted);border:1px solid var(--edge)}
input{background:none;border:none;color:var(--ink);font:inherit;width:215px}
.categories{margin:24px 0 20px}
.categories button{padding:9px 16px;border-radius:24px}
.categories button[aria-pressed=true]{background:var(--focus);color:var(--paper)}
.origin,.dl-section{padding:18px 0;border-bottom:1px solid var(--edge);font-size:14px;color:var(--muted)}
.downloads a{color:var(--focus)}
.dl-section{display:grid;grid-template-columns:165px 1fr;gap:14px;padding-block:22px}
.dl-section h2{font-size:18px;color:var(--ink);margin-bottom:6px}
.downloads-list>div>a:first-child{background:var(--paper);padding:12px;border-radius:12px;color:var(--ink);border:1px solid var(--edge);font-weight:550}
.downloads-list svg{color:var(--focus);width:16px}
.downloads-list>div>a:first-child:hover{border-color:var(--focus);color:var(--focus)}
.downloads-list>div>a+a{margin:8px}
small{font-size:12px;letter-spacing:0}
@media(max-width:700px){.dl-section{grid-template-columns:1fr}.dl-section>div:first-child{display:flex;justify-content:space-between}.categories button{padding:8px}.downloads-list>div{width:100%}small{margin-left:auto}.dl-title label{width:100%}.origin{font-size:12px}}
</style>
