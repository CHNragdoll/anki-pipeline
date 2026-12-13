<script setup lang="ts">
import ExcerptView from './ExcerptView.vue'
import MarkCounts from './MarkCounts.vue'
import type {Part,Box} from './paperSelection'
import {blockSelector,units,nearest,rangeKey,slices,clearMarks,highlight,type Run,type Spot} from './selection'
import Thread from './Thread.vue'
import {stamp} from './timeline'
import {MessageSquarePlus} from 'lucide-vue-next'
import ZoomControl from "./ZoomControl.vue"
import {computed,ref,onMounted,onBeforeUnmount,nextTick,watch} from 'vue'
import {Minus,Plus,List,X} from 'lucide-vue-next'
import BookLeaf from './BookLeaf.vue'
import {api} from './study'
import {titles,type Library} from './library'
const props=defineProps<{volume:string,start:number}>()
const initialLink=location.hash.split('/')[3]
const book=ref<Library[string]>(),query=ref(''),page=ref(1),zoom=ref(100),drawer=ref(false),err=ref(''),view=ref<HTMLElement>()
const rows=computed(()=>book.value?.toc.filter(([l,t])=>query.value.trim()?t.includes(query.value.trim()):l<=2)||[])
const active=computed(()=>rows.value.filter(r=>r[2]<=page.value).at(-1))
const heights=ref<Record<number,number>>({})
const estimate=ref(1000),top=ref(0),viewport=ref(900)
const offsets=computed(()=>{
 const a=[0]
 for(let i=1;i<=(book.value?.total||0);i++)a.push(a[i-1]+(heights.value[i]||estimate.value))
 return a
})
function locate(y:number){
 const a=offsets.value
 let low=1,high=a.length-1
 while(low<high){const mid=(low+high)>>1;if(a[mid]<=y)low=mid+1;else high=mid}
 return low
}
const visible=computed(()=>{
 const first=Math.max(1,locate(top.value)-2)
 const end=Math.min(book.value?.total||0,locate(top.value+viewport.value)+2)
 return Array.from({length:end-first+1},(_,i)=>first+i)
})
let observer:ResizeObserver,resize:ResizeObserver,saveTimer=0
let pending=Promise.resolve()
let queued=0
function save(){
 clearTimeout(saveTimer)
 const n=queued
 queued=0
 if(!n)return
 pending=pending.then(()=>api('state/notes-'+(props.volume==='math'?'math-review':props.volume)+'/2027/'+n,null)).then(()=>{err.value=''}).catch(()=>{err.value='阅读进度未保存'})
}
function track(n:number){
 if(!book.value)return
 page.value=n
 history.replaceState(null,'','#book/'+props.volume+'/'+n)
 queued=n
 clearTimeout(saveTimer)
 saveTimer=window.setTimeout(save,550)
}
function scroll(){
 const el=view.value
 if(!el||!book.value)return
 top.value=Math.max(0,el.scrollTop)
 const n=el.scrollTop+el.clientHeight>=el.scrollHeight-1?book.value.total:locate(top.value+Math.min(90,el.clientHeight*.15))
 if(n!==page.value)track(n)
}
let epoch=0
function position(y:number){
 const token=++epoch
 top.value=y
 nextTick(()=>{
  if(view.value&&token===epoch){view.value.scrollTop=y;top.value=view.value.scrollTop}
 })
}
function go(n:number){
 if(!book.value||!Number.isInteger(n)||n<1||n>book.value.total)return
 drawer.value=false
 position(offsets.value[n-1])
 track(n)
}
function update(entries:ResizeObserverEntry[]){
 if(!view.value||!book.value)return
 const anchor=locate(top.value+3),prior=offsets.value[anchor-1]
 for(const e of entries){
  const n=Number((e.target as HTMLElement).dataset.leaf)
  const h=e.target.getBoundingClientRect().height
  if(h>1&&e.target.isConnected)heights.value[n]=h
 }
 const delta=offsets.value[anchor-1]-prior
 if(delta)position(Math.max(0,top.value+delta))
}
const vMeasure={mounted:(el:HTMLElement)=>observer.observe(el),beforeUnmount:(el:HTMLElement)=>observer.unobserve(el)}
let width=0
function fit(){
 const el=view.value
 if(!el)return
 viewport.value=el.clientHeight
 if(width===el.clientWidth)return
 width=el.clientWidth
 reflow(Math.max(460,Math.min(width,850)*1.415))
}
// Hold the relative reading position within the visible page across zoom and rotation.
function reflow(nextEstimate:number){
 const anchor=locate(top.value+3)
 const start=offsets.value[anchor-1]
 const ratio=Math.max(0,(top.value-start)/(offsets.value[anchor]-start||1))
 const measured:Record<number,number>={}
 view.value?.querySelectorAll<HTMLElement>('.book-leaf').forEach(el=>{
  measured[Number(el.dataset.leaf)]=el.getBoundingClientRect().height
 })
 estimate.value=nextEstimate
 heights.value=measured
 if(book.value)position(offsets.value[anchor-1]+ratio*(measured[anchor]||nextEstimate))
}
watch(zoom,()=>reflow(estimate.value),{flush:'post'})
function keys(e:KeyboardEvent){if(e.key==='Escape')drawer.value=false}
watch(()=>props.start,n=>go(n))
onMounted(async()=>{
 window.addEventListener('keydown',keys)
 window.addEventListener('pagehide',save)
 observer=new ResizeObserver(entries=>requestAnimationFrame(()=>update(entries)))
 resize=new ResizeObserver(()=>requestAnimationFrame(fit))
 resize.observe(view.value!)
 fit()
 try{
  const item:Library[string]=(await api('notes'))[props.volume]
  if(!item)throw Error()
  if(!view.value)return
  book.value=item
  go(Math.floor(Math.max(1,Math.min(props.start,item.total))))
 }catch{err.value='未找到本地笔记，请检查资料包。'}
})
onBeforeUnmount(()=>{
 save()
 observer.disconnect();resize.disconnect()
 window.removeEventListener('keydown',keys)
 window.removeEventListener('pagehide',save)
})
const commenting=ref(false),current=ref(''),panel=ref(false)
type Note={uid:string,n:number,latest:string,preview:string,has_photo?:boolean,parts?:Part[],prompt?:string,response?:string,on_back?:boolean}
const threads=ref<Note[]>([]),pendingNote=ref<Note>()
const mode=ref(0),chosen=ref<Part[]>([]),touchSelect=ref(false)
const editing=ref(false),prompt=ref(''),response=ref(''),onBack=ref(false),saving=ref(false)
const marks=ref<Box[]>([])
const entries=computed(()=>{
 const map=new Map(threads.value.map(t=>[t.uid,t]))
 if(pendingNote.value&&!map.has(pendingNote.value.uid))map.set(pendingNote.value.uid,pendingNote.value)
 return map
})
const parts=(uid:string):Part[]=>entries.value.get(uid)?.parts||[{owner:uid.split(':').slice(0,2).join(':'),anchor:uid}]
const activeNote=computed(()=>entries.value.get(current.value))
function label(uid:string){
 const a=parts(uid),m=a[0].mode
 return '第 '+uid.split(':')[1]+' 页 · '+(m==='rect'?'框选':m==='block'?a.length+' 个块':uid.split(':').length>3?'选文':uid.endsWith(':0')?'整页':'段落 '+uid.split(':')[2])
}
async function readIndex(){
 try{threads.value=await api('threads/'+props.volume+'/index')}
 catch{err.value='批注读取失败'}
}
onMounted(async()=>{
 const link=initialLink
 await readIndex()
 if(link&&entries.value.has(link)){panel.value=commenting.value=true;visit(link)}
})
let pendingAnchor=''
function paint(){
 const root=view.value?.querySelector<HTMLElement>('.scrollbook')
 if(!root)return
 const base=root.getBoundingClientRect(),out:typeof marks.value=[]
 const visible=new Set(threads.value.map(t=>t.uid))
 if(panel.value&&current.value)visible.add(current.value)
 for(const leaf of root.querySelectorAll<HTMLElement>('[data-leaf]')){
  const prefix=props.volume+':'+leaf.dataset.leaf+':'
  const blocks=leaf.querySelectorAll<HTMLElement>(blockSelector)
  blocks.forEach((b,i)=>b.dataset.anchor=prefix+(b.tagName==='IMG'?0:i+1))
  const nodes=units(leaf)
  function draw(uid:string,p:Part){
   if(!p.anchor.startsWith(prefix))return
   const block=blocks[Number(p.anchor.split(':')[2])-1]||leaf.querySelector('img')
   const pieces=p.anchor.split(':').length===7?slices(nodes,p.anchor):block?[{el:block,left:0,right:100}]:[]
   for(const {el,left,right} of pieces){
    const b=el.getBoundingClientRect()
    const [x,y,w,h]=p.box||[left/100,0,(right-left)/100,1]
    out.push({uid,left:b.left-base.left+x*b.width,top:b.top-base.top+y*b.height,width:w*b.width,height:h*b.height})
    if(uid===pendingAnchor){
     pendingAnchor=''
     requestAnimationFrame(()=>{if(el.isConnected&&view.value)view.value.scrollTop+=el.getBoundingClientRect().top-view.value.getBoundingClientRect().top-110})
    }
   }
  }
  for(const uid of visible)if(uid.startsWith(prefix))for(const p of parts(uid))draw(uid,p)
  for(const p of chosen.value)draw('',p)
 }
 marks.value=out
}
const pins=computed(()=>marks.value.map(b=>{
 const m=entries.value.get(b.uid)
 return {uid:b.uid,top:b.top,left:b.left+b.width,n:m?.n||0,card:m?.on_back!=null}
}))
watch([threads,current,panel,chosen,offsets,zoom,visible],paint,{flush:'post'})
watch(current,()=>editing.value=false)
function changeMode(i:number){
 mode.value=i;current.value='';chosen.value=[];touchSelect.value=i===2;editing.value=false
}
function open(uid:string){
 commenting.value=panel.value=true
 current.value=uid;chosen.value=[]
 nextTick(()=>document.querySelector('.margin-notes')?.scrollTo(0,0))
}
function merge(a:Part[]){
 if(!a.length)return
 const existing=threads.value.find(t=>t.parts&&JSON.stringify(t.parts.map(p=>[p.anchor,p.mode,p.box||null]))===JSON.stringify(a.map(p=>[p.anchor,p.mode,p.box||null])))
 if(existing){open(existing.uid);return}
 const uid=a[0].owner+':group:'+crypto.randomUUID().replaceAll('-','')
 pendingNote.value={uid,n:0,parts:a,preview:'',latest:''}
 open(uid)
}
function edit(){
 const m=activeNote.value
 prompt.value=m?.prompt||'';response.value=m?.response||m?.preview||'';onBack.value=!!m?.on_back;editing.value=true
}
async function saveCard(){
 const uid=current.value
 saving.value=true
 try{
  await api('excerpts/'+uid,{parts:parts(uid),prompt:prompt.value,response:response.value,on_back:onBack.value})
  await readIndex();editing.value=false
 }catch{err.value='保存失败，请重试'}
 finally{saving.value=false}
}
type Drag={id:number,sx:number,sy:number,leaf:HTMLElement,nodes:Run[],start:Spot,key:string,block:HTMLElement|null}
let drag:Drag|undefined,suppress=false
const draft=ref<Box>()
function begin(e:PointerEvent){
 suppress=false
 const target=e.target as Element
 if(target.closest('.mark-count')||e.button!==0||!e.isPrimary||e.pointerType==='touch'&&!touchSelect.value&&mode.value!==1)return
 const leaf=target.closest<HTMLElement>('[data-leaf]'),block=target.closest<HTMLElement>('[data-anchor]')
 if(!leaf||(!block&&mode.value!==2))return
 const nodes=units(leaf)
 if(!nodes.length&&mode.value===0)return
 drag={id:e.pointerId,sx:e.clientX,sy:e.clientY,leaf,nodes,start:nodes.length?nearest(nodes,e.clientX,e.clientY):{i:0,x:0},key:'',block}
}
function move(e:PointerEvent){
 const d=drag
 if(!d||d.id!==e.pointerId||!view.value)return
 if(!suppress&&Math.hypot(e.clientX-d.sx,e.clientY-d.sy)<4)return
 if(!suppress&&e.buttons)view.value.setPointerCapture(e.pointerId)
 suppress=true
 if(mode.value){
  const base=d.leaf.parentElement!.getBoundingClientRect()
  draft.value={uid:'',left:Math.min(d.sx,e.clientX)-base.left,top:Math.min(d.sy,e.clientY)-base.top,width:Math.abs(d.sx-e.clientX),height:Math.abs(d.sy-e.clientY)}
  return
 }
 const key=rangeKey(d.nodes,d.start,nearest(d.nodes,e.clientX,e.clientY))
 if(d.key===key)return
 d.key=key;clearMarks(d.leaf)
 if(key)highlight(d.nodes,key,'#559eff59')
}
function end(e:PointerEvent){
 const d=drag
 if(!d||d.id!==e.pointerId)return
 if(e.type==='pointerup')move(e)
 drag=undefined;draft.value=undefined;clearMarks(d.leaf)
 if(e.type!=='pointerup')return
 const owner=props.volume+':'+d.leaf.dataset.leaf
 if(mode.value===1&&d.block){
  suppress=true
  const bs=Array.from(d.leaf.querySelectorAll<HTMLElement>(blockSelector))
  const i=bs.indexOf(d.block),j=bs.findIndex(b=>b===document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-anchor]'))
  const group=j<0?[d.block]:bs.slice(Math.min(i,j),Math.max(i,j)+1)
  const set=new Set(chosen.value.filter(p=>p.owner===owner).map(p=>p.anchor))
  for(const b of group){
   const id=b.dataset.anchor!
   if(group.length===1&&set.has(id))set.delete(id)
   else set.add(id)
  }
  current.value=''
  chosen.value=bs.filter(b=>set.has(b.dataset.anchor!)).map(b=>({owner,anchor:b.dataset.anchor!,mode:'block'}))
 }else if(mode.value===2&&suppress){
  const parts:Part[]=[]
  const runs=d.nodes.length?d.nodes:Array.from(d.leaf.querySelectorAll<HTMLImageElement>(':scope>img'))
  runs.forEach((el,i)=>{
   const r=el.getBoundingClientRect()
   const l=Math.max(r.left,Math.min(d.sx,e.clientX)),t=Math.max(r.top,Math.min(d.sy,e.clientY))
   const w=Math.min(r.right,Math.max(d.sx,e.clientX))-l,h=Math.min(r.bottom,Math.max(d.sy,e.clientY))-t
   if(w<1||h<1)return
   const x=(l-r.left)/r.width
   const anchor=d.nodes.length?rangeKey(d.nodes,{i,x:Math.round(x*1000)},{i,x:Math.round((x+w/r.width)*1000)}):owner+':0'
   if(anchor)parts.push({owner,anchor,mode:'rect',box:[x,(t-r.top)/r.height,Math.min(1,w/r.width),Math.min(1,h/r.height)]})
  })
  merge(parts)
 }else if(d.key){pendingAnchor='';open(d.key);touchSelect.value=false}
}
function choose(e:MouseEvent){
 if(suppress){suppress=false;return}
 const base=view.value!.querySelector('.scrollbook')!.getBoundingClientRect()
 const x=e.clientX-base.left,y=e.clientY-base.top
 const hit=marks.value.find(b=>b.uid&&x>=b.left&&x<=b.left+b.width&&y>=b.top&&y<=b.top+b.height)
 if(hit){open(hit.uid);return}
 const target=(e.target as Element).closest<HTMLElement>('[data-anchor]')
 if(target&&commenting.value&&!mode.value)open(target.dataset.anchor!)
}
function visit(id:string){
 chosen.value=[]
 current.value=id
 pendingAnchor=id
 go(Number(id.split(':')[1]))
 nextTick(paint)
}
function toggleNotes(){
 changeMode(0)
 touchSelect.value=false
 commenting.value=!commenting.value
 panel.value=commenting.value
 if(commenting.value){current.value='';readIndex()}
}
</script>
<template>
<div class="reader" :class="{commenting,panel,political:volume==='politics'}">
<div class="contents" :class="{shown:drawer}">
<div class="line"><a :href="'#home/'+volume">‹ 返回{{volume==='math'?'数学':'政治'}}专题</a><i/><button class="tocToggle" aria-label="关闭目录" @click="drawer=false"><X/></button></div>
<h2>{{titles[volume]}}</h2>
<input aria-label="搜索目录" v-model="query" type="search" placeholder="搜索全部书签">
<div class="toc">
<button v-for="(entry,j) in rows" :key="j" :class="{heading:entry[0]===1,soft:entry===active}" @click="go(entry[2])"><span>{{entry[1]}}</span><small>{{entry[2]}}</small></button>
<div v-if="book&&!rows.length">目录中未找到匹配项</div>
</div></div>
<div class="leaf">
<div class="bookbar"><button class="tocToggle" @click="drawer=true"><List/>目录</button>
<span class="position" aria-label="阅读进度">{{page}} / {{book?.total}}</span>
<ZoomControl v-model="zoom" :min="70" :max="300" :step="20" label="笔记"/><button class="annotate" aria-label="行间批注" title="行间批注" :aria-pressed="panel" @click="toggleNotes"><MessageSquarePlus/><span>批注</span></button></div>
<div v-if="err" role="alert">{{err}}</div>
<div class="pagesurface" ref="view" :class="{selecting:touchSelect}" @pointerdown="begin" @pointermove="move" @pointerup="end" @pointercancel="end" @dragstart.prevent @click="choose" tabindex="0" @scroll.passive="scroll">
<div class="scrollbook" :style="{height:offsets.at(-1)+'px','--estimate':estimate+'px'}">
<div class="book-leaf" v-for="n in visible" :key="n" v-measure :data-leaf="n" :style="{top:offsets[n-1]+'px'}">
<BookLeaf @ready="paint" :volume="volume" :n="n" :zoom="zoom"/>
</div>
<div v-for="(b,i) in draft?[...marks,draft]:marks" :key="i" class="book-mark" :class="{active:b.uid===current&&panel,picked:!b.uid}" :style="{left:b.left+'px',top:b.top+'px',width:b.width+'px',height:b.height+'px'}"/>
<MarkCounts :pins="pins" @open="open"/>
</div>
</div></div><div class="margin-notes" v-if="panel">
<div class="line"><b>行间批注 · {{threads.length}}</b><i/><button aria-label="关闭批注" @click="panel=false;commenting=false;changeMode(0)"><X/></button></div>
<div class="mode-tabs"><button v-for="(m,i) in ['字符','块选','框选']" :key="m" :aria-pressed="mode===i" @click="changeMode(i)">{{m}}</button></div>
<div v-if="mode===1&&chosen.length" class="block-bar"><button @click="chosen=[]">清空</button><button class="primary" @click="merge(chosen)">合并选取 · {{chosen.length}}</button></div>
<template v-if="current">
<button class="accent" @click="current=''">‹ 全书批注</button>
<button class="accent" @click="visit(current)">{{label(current)}} · {{activeNote?.n||0}} 条 · 定位原文</button>
<ExcerptView :key="current" :parts="parts(current)"/>
<div v-if="!editing" class="block-bar">
<button class="soft" @click="edit">{{activeNote?.on_back!=null?'编辑卡片':'制作卡片'}}</button>
<a v-if="activeNote?.on_back!=null" :href="'#review/all/free/'+current">查看卡片</a></div>
<form v-else class="make-card" @submit.prevent="saveCard">
<label>摘录位置<select v-model="onBack"><option :value="false">正面</option><option :value="true">背面</option></select></label>
<textarea v-model="prompt" maxlength="4000" aria-label="卡片问题" :placeholder="onBack?'正面问题（必填）':'正面提示（选填）'"/>
<textarea v-model="response" maxlength="6000" aria-label="卡片答案" :placeholder="onBack?'背面补充（选填）':'背面答案（必填）'"/>
<div class="block-bar"><button type="button" @click="editing=false">取消</button><button class="primary" :disabled="saving||!(onBack?prompt:response).trim()">保存卡片</button></div>
</form>

<Thread v-if="!editing" :parts="activeNote?.parts" :key="current" :uid="current" @saved="readIndex"/>
</template>
<template v-else>
<p class="hint">{{['拖选字符，可连续跨段。点按选中整段。','在同一页中点选多个段落，或拖选连续的块。','按住鼠标左键拖出矩形，松开后批注或制卡。'][mode]}}</p>
<button class="touch-mark soft" @click="touchSelect=!touchSelect">{{touchSelect?'取消划选':'用手指划选'}}</button>
<button class="soft" @click="current=volume+':'+page+':0'">在第 {{page}} 页写笔记</button>
<button class="anchor-link" v-for="t in threads" :key="t.uid" @click="visit(t.uid)"><span class="where">{{label(t.uid)}} · {{t.n}} 条</span><ExcerptView :parts="parts(t.uid)" compact/><span class="comment-body">{{t.preview||'手写照片'}}</span><small>{{t.has_photo?'含照片 · ':''}}{{stamp(t.latest)}}</small></button>
</template>
</div>
</div>
</template>
<style scoped>
.book-mark{position:absolute;pointer-events:none;background:#f6bb2445;border-bottom:1px solid #d6a133}
.book-mark.active{background:#ffbd296e}
.book-mark.picked{background:#559eff59;outline:1px solid var(--focus)}

.reader{display:grid;grid-template-columns:clamp(290px,26%,390px) minmax(0,1fr);flex:1;min-height:0;position:relative}
.contents,.leaf{display:flex;flex-direction:column;min-height:0;min-width:0}
.contents{padding:20px;background:var(--ground);border-right:1px solid var(--edge)}
.contents a{color:var(--focus);font-size:14px}
.contents h2{margin:14px 0}
.contents input{background:var(--paper);color:inherit;font:inherit;padding:10px;border-radius:8px;border:1px solid var(--edge);margin-bottom:12px}
.toc,.pagesurface{overflow:auto;overscroll-behavior:contain}
.toc button{white-space:normal;text-align:left;justify-content:space-between;width:100%;padding:9px 12px;line-height:1.55}
.toc .heading{font-weight:750;margin-top:8px;border-top:1px solid var(--edge);border-radius:0}
.bookbar{display:flex;align-items:center;justify-content:center;gap:6px;padding:8px;border-bottom:1px solid var(--edge)}

.pagesurface{flex:1;background:var(--wash);padding:18px}
.scrollbook{position:relative;overflow-anchor:none}
.pagesurface{overflow-anchor:none;scrollbar-gutter:auto}
.scrollbook .book-leaf{position:absolute;width:100%;display:flow-root;padding-bottom:12px}
.scrollbook .book-leaf:has(.political-flow){padding-bottom:0}
.position{font-size:14px;font-variant-numeric:tabular-nums;min-width:88px;text-align:center}
.pagesurface:focus{outline:none}
.scrollbook :deep(.political-flow){padding-block:12px;display:flow-root}

.tocToggle{display:none}
@media(max-width:800px){
.reader{grid-template-columns:minmax(0,1fr)}
.tocToggle{display:flex}
.contents{display:none;position:absolute;inset:0;z-index:3}
.contents.shown{display:flex}
.bookbar{gap:0;padding:5px 0}
.bookbar button,.bookbar select{font-size:12px;padding:5px;gap:2px}
.pagesurface{padding:4px}}
</style>
<style>
.political-flow{width:100%;background:transparent;color:var(--ink);margin:0;padding:clamp(14px,1.9vw,32px);font-size:calc(clamp(17px,1.35vw,20px)*var(--factor));line-height:1.88;overflow-wrap:anywhere}
.political-flow .letter{display:inline-block;max-width:100%;vertical-align:-.13em;fill:currentColor;overflow:visible}
.political-flow>svg{width:0;height:0}
.political-flow .para{margin:.6em 0}
.political-flow :is(.chapter,.section,.title,.point,.topic,.summary){color:#78333c;line-height:1.6;margin:1em 0 .55em;padding:0;border:none;display:block}
.political-flow :is(.title,.chapter){text-align:center;background:transparent;font-size:1.32em;padding:.35em}
.political-flow .title{color:var(--ink);border-radius:5px;margin-top:0}
.political-flow .section,.political-flow .summary{background:transparent;padding:.3em .5em}
.political-flow .topic{font-size:1.16em;stroke:currentColor;stroke-width:.018}
.political-flow .point{padding-left:.5em;border-left:3px solid #823e46}
.political-flow .callout{--tint:#4d6486;padding:.6em 1em;border:1px solid var(--tint);border-left:4px solid var(--tint);border-radius:6px;margin:1em 0;background:color-mix(in srgb,var(--tint) 4%,white)}
.political-flow .tag{color:var(--tint);stroke:currentColor;stroke-width:.012}
.political-flow .PoliticsExercise{--tint:#655274}
.political-flow .PoliticsCalloutRecall{--tint:#875b32}
.political-flow .PoliticsCalloutWarning{--tint:#9d4936}
.political-flow .PoliticsSolution{--tint:#535a69}
.political-flow .diagram{width:100%;max-width:38em;margin:1em auto;display:block}
.political-flow .eq{display:inline-block;vertical-align:middle;margin:.3em .15em;max-width:100%}
.political-flow .tablewrap{overflow:auto;margin:1em 0}
.political-flow table{width:100%;border-collapse:collapse;font-size:.92em}
.political-flow td{min-width:6.5em;border:1px solid #cebfbd;padding:.5em;line-height:1.7}
.political-flow tr:first-child{font-weight:650}
.political-flow .caption{text-align:center;color:#766661;font-size:.88em}
</style>
<style>
.political-flow .token{display:inline-block;max-width:100%;white-space:nowrap;line-height:1.15;vertical-align:baseline}
.political-flow .entry{display:block;padding:.5em 0;border-bottom:1px solid #e8e3dd;color:#3e3431}
.political-flow .entry:hover{background:#f9ede5}
.political-flow .level1,.political-flow .level2{color:#823e46;font-weight:700}
.political-flow .level3{padding-left:.8em}
.political-flow .level4{padding-left:1.6em}
</style>

<style>
.app .study .reader.political .pagesurface{background:transparent;border-radius:0;padding-inline:0}
.reader.political .scrollbook .political-flow{padding-block:5px}
.reader.political .political-flow .letter{background-color:transparent!important}
.reader.political .political-flow .callout{background:transparent}
.reader.political .political-flow td{border-color:color-mix(in srgb,var(--ink) 20%,transparent)}
.dark .political-flow :is(.chapter,.section,.title,.point,.topic,.summary,.entry,.level1,.level2){color:#ffc5b9}
.dark .political-flow .letter path[style*="color:"]{filter:invert(1) hue-rotate(180deg)}
.dark .political-flow :is(.caption,.tag){color:#bfcee0}
.dark .political-flow .entry:hover{background:var(--wash)}
</style>

<style scoped>

:global(.app .study .reader.panel){grid-template-columns:clamp(240px,21%,310px) minmax(0,1fr) clamp(280px,23%,380px)}
.margin-notes{min-width:0;overflow:auto;background:var(--paper);padding:18px;border-left:1px solid var(--edge);font-size:14px}
.margin-notes .line{margin-bottom:12px}.anchor-link{display:block;text-align:left;width:100%;padding:14px 0;border-bottom:1px solid var(--edge)}.anchor-link small{display:block;color:var(--muted);margin-top:6px}
.annotate{display:flex;align-items:center;gap:4px}.annotate[aria-pressed=true]{color:var(--focus)}
.reader :deep(.annotated-now){box-shadow:inset 3px 0 #d49b15}
@media(max-width:1100px){:global(.app .study .reader.panel){grid-template-columns:minmax(0,1fr) 285px}.panel .contents:not(.shown){display:none}.panel .tocToggle{display:flex}.panel .contents.shown{position:absolute;inset:0;z-index:4}}
@media(max-width:800px){:global(.app .study .reader.panel){grid-template-columns:minmax(0,1fr)}.margin-notes{position:absolute;inset:auto 0 0;max-height:46%;z-index:2;border-top:1px solid var(--edge);border-radius:18px 18px 0 0;box-shadow:0 -6px 24px #16233214}.annotate span{display:none}.bookbar .position{min-width:58px;font-size:11px}.bookbar :deep(.zoom-track){display:none}}
</style>

<style scoped>

.pagesurface :deep(.political-flow){user-select:none;-webkit-user-select:none;cursor:text}
.pagesurface.selecting :deep([data-anchor]){touch-action:none}
.reader .pagesurface :deep([data-marks]){cursor:pointer}
.reader .pagesurface :deep([data-anchor]:not(.annotated-now)){cursor:text}
.margin-notes .hint{font-size:13px;line-height:1.7;color:var(--muted)}
.margin-notes .where{font-size:12px;color:var(--muted);font-weight:500}
.margin-notes button.anchor-link{display:block;height:auto;white-space:normal;padding:14px 5px;border-radius:0}
.anchor-link:hover{background:var(--pale)}
.anchor-link .comment-body{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;font-size:14px;line-height:1.55;font-weight:500}
.anchor-link small{font-size:11px;font-weight:400;font-variant-numeric:tabular-nums}
.touch-mark{display:none}
@media(pointer:coarse){.touch-mark{display:inline-flex;margin-right:5px}}
</style>
