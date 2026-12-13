<script setup lang="ts">
import Excerpt from './Excerpt.vue'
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
const threads=ref<{uid:string,n:number,latest:string,preview:string,has_photo:boolean}[]>([])
const label=(id:string)=>'第 '+id.split(':')[1]+' 页 · '+(id.split(':').length>3?'选文':id.endsWith(':0')?'整页':'段落 '+id.split(':')[2])
async function readIndex(){
 try{threads.value=await api('threads/'+props.volume+'/index')}
 catch{err.value='批注读取失败'}
}
onMounted(readIndex)
let pendingAnchor=''
function paint(){
 const root=view.value
 if(!root)return
 const counts=new Map(threads.value.map(t=>[t.uid,t.n]))
 for(const leaf of root.querySelectorAll<HTMLElement>('[data-leaf]')){
  const prefix=props.volume+':'+leaf.dataset.leaf+':'
  const blocks=leaf.querySelectorAll<HTMLElement>(blockSelector)
  clearMarks(leaf)
  const selected=panel.value?current.value:''
  const ranges=threads.value.map(t=>t.uid).filter(id=>id.startsWith(prefix)&&id.split(':').length===7&&id!==selected)
  if(selected.startsWith(prefix)&&selected.split(':').length===7)ranges.push(selected)
  if(ranges.length){
   const nodes=units(leaf)
   for(const id of ranges){
    highlight(nodes,id,id===selected?'#f4ad2780':'#f4c95666')
    if(pendingAnchor===id){
     const el=slices(nodes,id)[0]?.el
     if(el){
      pendingAnchor=''
      requestAnimationFrame(()=>{if(el.isConnected)root.scrollTop+=el.getBoundingClientRect().top-root.getBoundingClientRect().top-110})
     }
    }
   }
  }
  blocks.forEach((block,i)=>{
   const uid=prefix+(block.tagName==='IMG'?0:i+1)
   block.dataset.anchor=uid
   const n=counts.get(uid)
   if(n)block.dataset.comments=String(n)
   else delete block.dataset.comments
   block.classList.toggle('annotated-now',current.value===uid&&panel.value)
   if(uid===pendingAnchor){
    pendingAnchor=''
    requestAnimationFrame(()=>{if(block.isConnected)root.scrollTop+=block.getBoundingClientRect().top-root.getBoundingClientRect().top-40})
   }
  })
 }
}
watch([threads,current,panel],paint,{flush:'post'})
const touchSelect=ref(false)
let drag:{id:number,sx:number,sy:number,leaf:HTMLElement,nodes:Run[],start:Spot,key:string}|undefined
let suppress=false
function begin(e:PointerEvent){
 suppress=false
 if(e.button!==0||!e.isPrimary||e.pointerType==='touch'&&!touchSelect.value)return
 const leaf=(e.target as Element).closest<HTMLElement>('[data-leaf]')
 if(!leaf||!(e.target as Element).closest('[data-anchor]'))return
 const nodes=units(leaf)
 if(!nodes.length)return
 drag={id:e.pointerId,sx:e.clientX,sy:e.clientY,leaf,nodes,start:nearest(nodes,e.clientX,e.clientY),key:''}
}
function move(e:PointerEvent){
 const d=drag
 if(!d||d.id!==e.pointerId||!view.value)return
 if(!suppress&&Math.hypot(e.clientX-d.sx,e.clientY-d.sy)<4)return
 if(!suppress&&e.buttons)view.value.setPointerCapture(e.pointerId)
 suppress=true
 const key=rangeKey(d.nodes,d.start,nearest(d.nodes,e.clientX,e.clientY))
 if(d.key===key)return
 d.key=key
 clearMarks(d.leaf)
 if(key)highlight(d.nodes,key,'#559eff59')
}
function end(e:PointerEvent){
 const d=drag
 if(!d||d.id!==e.pointerId)return
 if(e.type==='pointerup')move(e)
 drag=undefined
 if(e.type==='pointerup'&&d.key){
  pendingAnchor=''
  commenting.value=true
  panel.value=true
  current.value=d.key
  touchSelect.value=false
  nextTick(()=>{paint();if(innerWidth>800)document.querySelector<HTMLTextAreaElement>('.margin-notes textarea')?.focus({preventScroll:true})})
 }else if(suppress)paint()
}
function choose(e:MouseEvent){
 if(suppress){suppress=false;return}
 const mark=(e.target as Element).closest<HTMLElement>('[data-marks]')
 if(mark){
  const rect=mark.getBoundingClientRect(),pos=100*(e.clientX-rect.left)/rect.width
  const nodes=units(mark.closest('[data-leaf]')!)
  const hit=mark.dataset.marks!.split(' ').find(id=>slices(nodes,id).some(s=>s.el===mark&&pos>=s.left&&pos<=s.right))
  if(hit){current.value=hit;panel.value=true;commenting.value=true;return}
 }
 const target=(e.target as Element).closest<HTMLElement>('[data-anchor]')
 if(!target||(!commenting.value&&!target.dataset.comments))return
 pendingAnchor=''
 commenting.value=true
 current.value=target.dataset.anchor!
 panel.value=true
}
function visit(id:string){
 current.value=id
 pendingAnchor=id
 go(Number(id.split(':')[1]))
 nextTick(paint)
}
function toggleNotes(){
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
</div></div>
</div></div><div class="margin-notes" v-if="panel">
<div class="line"><b>行间批注</b><i/><button aria-label="关闭批注" @click="panel=false;commenting=false;touchSelect=false"><X/></button></div>
<template v-if="current">
<button class="accent" @click="current=''">‹ 全书批注</button>
<h3>{{label(current)}}</h3><Excerpt :key="current" :uid="current"/>
<Thread :key="current" :uid="current" @saved="readIndex"/>
</template>
<template v-else>
<p class="hint">拖选字词或公式写批注，单击可批注整段。</p>
<button class="touch-mark soft" @click="touchSelect=!touchSelect">{{touchSelect?'取消划选':'用手指划选'}}</button>
<button class="soft" @click="current=volume+':'+page+':0'">在第 {{page}} 页写笔记</button>
<button class="anchor-link" v-for="t in threads" :key="t.uid" @click="visit(t.uid)"><span class="where">{{label(t.uid)}} · {{t.n}} 条</span><Excerpt :uid="t.uid"/><span class="comment-body">{{t.preview||'手写照片'}}</span><small>{{t.has_photo?'含照片 · ':''}}{{stamp(t.latest)}}</small></button>
</template>
</div>
</div>
</template>
<style scoped>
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
.reader :deep([data-comments]),.reader :deep(.annotated-now){background-color:color-mix(in srgb,#f7bd33 17%,transparent)!important;cursor:pointer;border-radius:5px}
.reader :deep(.annotated-now){box-shadow:inset 3px 0 #d49b15}
.reader :deep([data-comments]){position:relative}
.reader :deep([data-comments]::after){content:attr(data-comments);position:absolute;right:0;top:0;color:var(--focus);background:var(--pale);border-radius:10px;font:600 11px/18px system-ui;text-align:center;min-width:18px;transform:translateY(-55%)}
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
