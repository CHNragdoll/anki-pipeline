<script setup lang="ts">
import {request} from './session'
import Drill from './Drill.vue'
const practice=ref(location.hash!=='#reader')
import {ref,computed,onMounted} from 'vue'
import {Bookmark,BookOpen,ChevronLeft,ChevronRight,Menu,Minus,Plus,RotateCcw,X,NotebookPen,Moon,Sun,Library} from 'lucide-vue-next'
type Item={book:string,yr:number,page:number}
type Mark=Item & {saved:boolean,review:boolean,note:string}
const subjects:Record<string,string>={math1:'数学一',math2:'数学二',math3:'数学三',politics:'政治',english1:'英语一',english2:'英语二',cs408:'计算机 408',management199:'管理类 199',economics396:'经济类 396'}
const catalog=ref<Record<string,Record<number,number>>>({}),marks=ref<Mark[]>([]),reading=ref<Item[]>([])
const current=ref<Item>({book:'math1-q',yr:2026,page:1})
const subject=computed(()=>current.value.book.split('-')[0])
const years=computed(()=>Object.keys(catalog.value[subject.value+'-q']||{}).map(Number).sort((a,b)=>b-a))
const total=computed(()=>catalog.value[current.value.book]?.[current.value.yr]||0)
const zoom=ref(100), dark=ref(localStorage.theme==='dark'), drawer=ref(''), filter=ref('saved'),error=ref(''),ready=ref(false),busy=ref(false),failed=ref(false)
const note=ref(''),viewer=ref<HTMLElement>(),draft=ref(false)
const url=(i:Item)=>'/'+i.book+'/'+i.yr+'/'+i.page
const active=computed(()=>marks.value.find(m=>url(m)===url(current.value)))
const matches=computed(()=>marks.value.filter(m=>filter.value==='saved'?m.saved:filter.value==='review'?m.review:m.note))
async function load(){
 try{
 const res=await Promise.all(['/api/catalog','/api/state'].map(async u=>{const r=await request(u);if(!r.ok)throw Error();return r.json()}))
 catalog.value=res[0];marks.value=res[1].marks;reading.value=res[1].reading
 const last=reading.value.find(r=>catalog.value[r.book]?.[r.yr]>=r.page)
 if(last)current.value=last
 ready.value=true;error.value=''
 }catch{error.value='本地服务连接失败，请刷新后重试'}
}
onMounted(load)
async function write(i:Item,data?:object){
 const r=await request('/api/state'+url(i),{method:'PUT',headers:{'Content-Type':'application/json','X-Study':'local'},body:JSON.stringify(data??null)})
 if(!r.ok)throw Error()
}
function close(){
 if(draft.value&&!confirm('放弃尚未保存的笔记？'))return false
 drawer.value='';draft.value=false;return true
}
function show(t:string){if(close()){drawer.value=t;note.value=active.value?.note||''}}
async function go(book:string,yr:number,page?:number){
 if(busy.value||!close())return
 const end=catalog.value[book]?.[yr]
 if(!end)return
 const pos=page??reading.value.find(i=>i.book===book&&i.yr===yr)?.page??1
 const i={book,yr,page:Math.min(end,Math.max(1,pos))}
 busy.value=true;error.value='';failed.value=false;current.value=i
 viewer.value?.scrollTo(0,0)
 try{await write(i);reading.value=[i,...reading.value.filter(r=>r.book!==book||r.yr!==yr)]}
 catch{error.value='阅读进度未保存，请检查服务'}finally{busy.value=false}
}
function choose(s:string){const b=s+'-q';go(b,catalog.value[b][current.value.yr]?current.value.yr:Math.max(...Object.keys(catalog.value[b]).map(Number)))}
async function change(key:'saved'|'review'|'note'){
 if(busy.value)return
 const m={...current.value,saved:active.value?.saved??false,review:active.value?.review??false,note:active.value?.note??''}
 if(key==='note')m.note=note.value.trim()
 else m[key]=!m[key]
 busy.value=true;error.value=''
 try{await write(m,m);marks.value=[m,...marks.value.filter(i=>url(i)!==url(m))].filter(i=>i.saved||i.review||i.note)
 if(key==='note'){draft.value=false;close()}}
 catch{error.value='保存失败，请重试'}finally{busy.value=false}
}
function theme(){dark.value=!dark.value;localStorage.theme=dark.value?'dark':'light'}
function turn(d:number){go(current.value.book,current.value.yr,current.value.page+d)}
window.addEventListener('keydown',e=>{
 if(practice.value)return
 if(drawer.value||!ready.value||/INPUT|TEXTAREA|SELECT/.test((e.target as HTMLElement).tagName))return
 if(e.key==='ArrowRight'&&current.value.page<total.value)turn(1)
 if(e.key==='ArrowLeft'&&current.value.page>1)turn(-1)
})
</script>
<template>
<div class="app" :class="{dark}">
<Drill v-if="practice" :subjects="subjects" :dark="dark" @theme="theme" @read="(s,y)=>{practice=false;go(s+'-q',y)}"/>
<template v-else>
<header><button class="mobile" aria-label="选择科目" @click="show('nav')"><Menu/></button><img src="/mark.svg"><strong>研习室</strong><small>Anki Pipeline</small><i/><button @click="close() && (practice=true)">返回研习室</button><button @click="show('list')"><Library/>我的复习</button><button aria-label="切换主题" @click="theme"><Sun v-if="dark"/><Moon v-else/></button></header>
<div v-if="error" role="alert">{{error}}</div>
<main v-if="ready">
<aside :class="{open:drawer==='nav'}">
<div class="label">真题库<button class="mobile" @click="close"><X/></button></div>
<div class="subjects"><button v-for="(v,k) in subjects" :key="k" :class="{selected:subject===k}" @click="choose(String(k))">{{v}}</button></div>
<div class="label">考试年份 <span>{{years.length}} 套</span></div>
<div class="years"><button v-for="y in years" :key="y" :class="{selected:current.yr===y}" @click="go(subject+'-q',y)">{{y}}</button></div>
</aside>
<section>
<nav><b>{{current.yr}} · {{subjects[subject]}}</b><div class="tabs"><button v-for="(t,k) in {'-q':'原卷','-a':'详解'}" :key="k" :disabled="!catalog[subject+k]?.[current.yr]" :class="{selected:current.book===subject+k}" @click="go(subject+k,current.yr)">{{t}}</button></div><i/>
<button aria-label="收藏" :class="{on:active?.saved}" @click="change('saved')"><Bookmark :fill="active?.saved?'currentColor':'none'"/><span>收藏</span></button>
<button aria-label="待复习" :class="{on:active?.review}" @click="change('review')"><RotateCcw/><span>待复习</span></button>
<button aria-label="笔记" :class="{on:active?.note}" @click="show('note')"><NotebookPen/><span>笔记</span></button></nav>
<div class="surface" ref="viewer"><p v-if="failed">页面加载失败，请检查离线资源包。</p>
<img v-else :key="url(current)" class="sheet" :src="'/api/svg'+url(current)" :style="{width:'min('+zoom+'%, '+zoom*8+'px)'}" @error="failed=true" :alt="subjects[subject]+' 第 '+current.page+' 页'"></div>
<footer><button :disabled="current.page===1" @click="turn(-1)" aria-label="上一页"><ChevronLeft/></button>
<select aria-label="页码" :value="current.page" @change="go(current.book,current.yr,Number(($event.target as HTMLSelectElement).value))"><option v-for="p in total" :key="p" :value="p">{{p}} / {{total}}</option></select>
<button :disabled="current.page===total" @click="turn(1)" aria-label="下一页"><ChevronRight/></button><i/>
<button aria-label="缩小" :disabled="zoom<=60" @click="zoom-=20"><Minus/></button><button @click="zoom=100">{{zoom}}%</button><button aria-label="放大" :disabled="zoom>=260" @click="zoom+=20"><Plus/></button></footer>
</section>
<div v-if="drawer" class="shade" @click="close"></div>
<article v-if="drawer==='list'||drawer==='note'">
<div class="label">{{drawer==='note'?'本页笔记':'我的复习'}}<button @click="close"><X/></button></div>
<template v-if="drawer==='note'"><b>{{subjects[subject]}} · {{current.yr}} · 第 {{current.page}} 页</b><textarea v-model="note" @input="draft=true" maxlength="4000" placeholder="记录思路、易错点或题号…"></textarea><button class="selected" @click="change('note')">保存笔记</button></template>
<template v-else><div class="tabs"><button v-for="(v,k) in {saved:'收藏',review:'待复习',note:'笔记'}" :key="k" :class="{selected:filter===k}" @click="filter=k">{{v}}</button></div>
<p v-if="!matches.length">暂无记录，可在阅读时标记页面。</p>
<button class="entry" v-for="m in matches" :key="url(m)" @click="go(m.book,m.yr,m.page)"><BookOpen/>{{subjects[m.book.split('-')[0]]}} · {{m.yr}} {{m.book.endsWith('q')?'原卷':'详解'}} · P{{m.page}}<em v-if="m.note">{{m.note}}</em></button></template></article>
</main></template></div>
</template>
