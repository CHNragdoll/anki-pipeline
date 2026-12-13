<script setup lang="ts">
import {ref,computed,onMounted,onUnmounted,watch,nextTick} from 'vue'
import MarkCounts from './MarkCounts.vue'
import Thread from './Thread.vue'
import {stamp} from './timeline'
import ExcerptView from './ExcerptView.vue'
import {api,type Q} from './study'
import {blocks,rectangle,readAreas,paint,selector,nearest,selection,type Box,type Part,type Point} from './paperSelection'
import {X} from 'lucide-vue-next'
const props=defineProps<{active:boolean,items:Q[]}>()
const emit=defineEmits<{done:[],open:[],locate:[n:number,translate:boolean]}>()
const host=ref<HTMLElement>(),editor=ref<HTMLElement>(),current=ref(''),error=ref('')
const modes=['字符','块选','框选']
const mode=ref(0),chosen=ref<Part[]>([]),picked=ref<Box[]>([])
const editing=ref(false),saving=ref(false),prompt=ref(''),response=ref(''),onBack=ref(false),notice=ref('')
function same(p:Part,q:Part){
 return p.owner===q.owner&&(p.option||q.option?p.option===q.option:p.anchor===q.anchor)
}
function changeMode(i:number){
 cancel();mode.value=i;chosen.value=[];current.value='';touch.value=i===2;schedule()
}
function edit(){
 const m=entries.value.get(current.value)
 prompt.value=m?.prompt||''
 response.value=m?.response||m?.preview||''
 onBack.value=!!m?.on_back
 editing.value=true;notice.value=''
}
async function saveCard(){
 const id=current.value
 if(saving.value||!(onBack.value?prompt:response).value.trim())return
 saving.value=true
 try{
  const segments=parts(id).map(p=>({...p,owner:p.owner||owners.value[source(id)!.n]}))
  await api('excerpts/'+id,{parts:segments,prompt:prompt.value,response:response.value,on_back:onBack.value})
  await load()
  if(id===current.value){editing.value=false;notice.value='已加入间隔复习'}
 }catch{notice.value='保存失败，请重试'}
 finally{saving.value=false}
}
type Mark={prompt?:string,response?:string,on_back?:boolean,uid:string,n:number,preview:string,latest:string,parts?:Part[]}
const boxes=ref<Box[]>([]),draft=ref<Box[]>([]),marks=ref<Mark[]>([])
const pending=ref<Mark>(),touch=ref(false)
const owners=computed(()=>props.items.map(q=>q.id))
const entries=computed(()=>{
 const map=new Map(marks.value.map(m=>[m.uid,m]))
 if(pending.value&&!map.has(pending.value.uid))map.set(pending.value.uid,pending.value)
 return map
})
function parts(uid:string){return entries.value.get(uid)?.parts||[{owner:'',anchor:uid}]}
let paper:HTMLElement,frame=0
function redraw(){
 const visible=list.value.slice()
 if(current.value&&!visible.some(m=>m.uid===current.value)&&pending.value)visible.push(pending.value)
 const wanted=new Set(visible.flatMap(m=>parts(m.uid).map(p=>p.anchor.split(':').slice(0,3).join(':'))))
 const areas=wanted.size?readAreas(paper,owners.value,wanted):[]
 const bs=chosen.value.length||visible.some(m=>m.parts?.[0].mode==='block')?blocks(paper,owners.value):[]
 picked.value=bs.filter(b=>chosen.value.some(p=>same(p,b.part))).map(b=>b.box)
 boxes.value=visible.flatMap(m=>parts(m.uid)[0].mode==='block'?
  bs.filter(b=>parts(m.uid).some(p=>same(p,b.part))).map(b=>({...b.box,uid:m.uid})):
  paint(areas,parts(m.uid),m.uid))
}
const pins=computed(()=>boxes.value.map(b=>{
 const m=entries.value.get(b.uid)
 return {uid:b.uid,top:b.top,left:b.left+b.width,n:m?.n||0,card:m?.on_back!=null}
}))
function schedule(){cancelAnimationFrame(frame);frame=requestAnimationFrame(redraw)}
async function load(){
 try{marks.value=await api('paper-marks');error.value='';schedule()
 const link=location.hash.split('/')[5]
 if(link&&marks.value.some(m=>m.uid===link)&&!current.value)await visit(link)}
 catch{error.value='批注读取失败'}
}
const sources=computed(()=>{
 const map=new Map<string,{n:number,label:string,translate:boolean}>()
 props.items.forEach((q,n)=>{
  const put=(id:string,side:string,label:string,translate=false)=>{
   const key=id+':'+side
   if(!map.has(key))map.set(key,{n,label:'第 '+(q.full?.number??n+1)+' 题 · '+label,translate})
  }
  put(q.id,'q','题面');put(q.id,'a','解析');put(q.id,'m','材料');put(q.id,'f','配图')
  for(const block of q.full?.before||[]){
   if(block.src)put(block.src.id,'p','阅读材料')
   if(block.zh)put(block.zh.id,'p','材料译文',true)
  }
  for(const block of q.full?.writing||[])put(block.id,'p','写作')
  if(q.full?.translation)put(q.full.translation.id,'p','题目译文',true)
 })
 return map
})
function geometry(part:Part){
 const [,id,side]=part.anchor.split(':')
 const q=props.items[owners.value.indexOf(part.owner||id)]
 if(side!=='p')return q?.sizes[side]?{size:q.sizes[side],lines:q.lines[side]}:undefined
 const full=q?.full??props.items[sources.value.get(id+':p')?.n??-1]?.full
 return [full?.translation,...(full?.writing||[]),...(full?.before||[]).flatMap(b=>[b.src,b.zh])].find(asset=>asset?.id===id)
}
function source(uid:string){
 const range=parts(uid),first=range[0]
 const meta=sources.value.get(first.anchor.split(':').slice(1,3).join(':'))
 if(!meta)return
 const n=first.owner?owners.value.indexOf(first.owner):meta.n
 if(n<0)return
 const label=meta.label.replace(/^第 .*? 题/,'第 '+(props.items[n].full?.number??n+1)+' 题')
 return {n,label:label+(first.mode==='rect'?' · 框选':first.mode==='block'?' · '+range.length+' 个块':range.length>1?' · 跨 '+range.length+' 段':''),translate:range.some(p=>sources.value.get(p.anchor.split(':').slice(1,3).join(':'))?.translate)}
}
const list=computed(()=>marks.value.filter(m=>source(m.uid)))
function show(uid:string){
 const opening=!props.active
 if(opening)emit('open')
 current.value=uid
 if(opening)nextTick(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>{
  if(current.value===uid)host.value?.querySelector('.selected')?.scrollIntoView({block:'nearest'})
 })))
 nextTick(()=>{editor.value?.scrollTo(0,0);if(innerWidth>800)editor.value?.querySelector('textarea')?.focus({preventScroll:true})})
}
async function visit(uid:string){
 const target=source(uid)
 if(!target)return
 show(uid)
 if(!boxes.value.some(b=>b.uid===uid)||target.translate||parts(uid).length>1){
  emit('locate',target.n,target.translate)
  await nextTick()
  for(const part of parts(uid)){
   if(part.anchor.split(':')[2]!=='a')continue
   const item=document.getElementById('item-'+(part.owner?owners.value.indexOf(part.owner):target.n))
   if(!item?.querySelector('.answer'))item?.querySelector<HTMLButtonElement>('.show-answer')?.click()
  }
 }
 for(let i=0;i<45&&current.value===uid;i++){
  await new Promise(requestAnimationFrame)
  const index=boxes.value.findIndex(b=>b.uid===uid)
  if(index<0||i<3)continue
  host.value?.querySelectorAll('.paper-mark')[index]?.scrollIntoView({block:'center'})
  return
 }
}
type Areas=ReturnType<typeof readAreas>
type Drag={bs?:ReturnType<typeof blocks>,id:number,el:HTMLElement,start:Point,point:Point,areas?:Areas,velocity:number}
let drag:Drag|undefined,auto=0,suppress=false
function local(point:Point){
 const base=paper.getBoundingClientRect()
 return {x:point.x-base.left,y:point.y-base.top}
}
function begin(e:PointerEvent){
 if(drag)cancel()
 suppress=false
 if(e.button!==0||!e.isPrimary||e.pointerType==='touch'&&!touch.value&&mode.value!==1)return
 const target=e.target as Element
 if(target.closest('.mark-count,textarea,input,.qtop,.full-index,.journal,dialog,.study-watch'))return
 const el=mode.value===2?paper:(mode.value===1?target.closest<HTMLElement>('.choices button'):null)??target.closest<HTMLElement>(selector)
 if(!el||el.closest('dialog'))return
 const point={x:e.clientX,y:e.clientY}
 drag={id:e.pointerId,el,start:local(point),point,velocity:0}
}
function range(d:Drag,tap=false){
 const areas=d.areas??=readAreas(paper,owners.value)
 if(!areas.some(a=>a.el===d.el))return []
 const start=nearest(areas,d.start,d.el)
 const finish=nearest(areas,local(d.point),areas[start.area].fixed?d.el:undefined)
 return selection(areas,start,finish,tap)
}
function blockRange(d:Drag){
 const bs=d.bs??=blocks(paper,owners.value)
 const i=bs.findIndex(b=>b.el===d.el)
 if(i<0)return []
 const {x,y}=local(d.point)
 let j=i,dist=Infinity
 bs.forEach(({box:b},k)=>{
  const score=Math.hypot(Math.max(0,b.left-x,x-b.left-b.width),Math.max(0,b.top-y,y-b.top-b.height))
  if(score<dist){j=k;dist=score}
 })
 return bs.slice(Math.min(i,j),Math.max(i,j)+1)
}
function preview(){
 auto=0
 if(!drag)return
 const scroller=paper.parentElement!
 if(drag.velocity)scroller.scrollTop+=drag.velocity
 if(mode.value===2){
  const a=drag.start,b=local(drag.point)
  draft.value=[{uid:'',left:Math.min(a.x,b.x),top:Math.min(a.y,b.y),width:Math.abs(a.x-b.x),height:Math.abs(a.y-b.y)}]
 }else if(mode.value===1)draft.value=blockRange(drag).map(b=>b.box)
 else draft.value=paint(drag.areas??=readAreas(paper,owners.value),range(drag),'')
 if(drag.velocity)auto=requestAnimationFrame(preview)
}
function move(e:PointerEvent){
 const d=drag
 if(!d||d.id!==e.pointerId)return
 d.point={x:e.clientX,y:e.clientY}
 const pt=local(d.point)
 if(!suppress&&Math.hypot(pt.x-d.start.x,pt.y-d.start.y)<4)return
 if(!suppress&&e.buttons&&paper.hasPointerCapture(e.pointerId)===false)paper.setPointerCapture(e.pointerId)
 suppress=true
 const bounds=paper.parentElement!.getBoundingClientRect()
 d.velocity=Math.min(16,Math.max(0,e.clientY-bounds.bottom+32)/2)-Math.min(16,Math.max(0,bounds.top+32-e.clientY)/2)
 if(!auto)auto=requestAnimationFrame(preview)
}
function cancel(){
 cancelAnimationFrame(auto);auto=0;drag=undefined;draft.value=[]
}
function end(e:PointerEvent){
 const d=drag
 if(!d||d.id!==e.pointerId)return
 if(e.type==='pointerup')move(e)
 cancel()
 if(e.type!=='pointerup')return
 if(mode.value===1){
  const group=blockRange(d)
  if(!group.length)return
  current.value=''
  const next=[...chosen.value]
  for(const b of group){
   const i=next.findIndex(p=>same(p,b.part))
   if(i===-1)next.push(b.part)
   else if(group.length===1)next.splice(i,1)
  }
  chosen.value=d.bs!.filter(b=>next.some(p=>same(p,b.part))).map(b=>b.part)
  suppress=true;schedule();return
 }
 if(!suppress){
  const {x,y}=d.start
  const hit=boxes.value.find(v=>x>=v.left&&x<=v.left+v.width&&y>=v.top&&y<=v.top+v.height)
  if(hit){suppress=true;show(hit.uid);return}
  if(!props.active)return
 }
 if(mode.value===2&&!suppress)return
 const selected=mode.value===2?rectangle(readAreas(paper,owners.value),d.start,local(d.point)):range(d,!suppress)
 if(!selected.length)return
 suppress=true;touch.value=mode.value===2
 commit(selected)
}
function commit(selected:Part[]){
 chosen.value=[];schedule()
 const existing=list.value.find(m=>{
  const group=parts(m.uid)
  return group.length===selected.length&&group.every((p,i)=>(p.mode||'text')===(selected[i].mode||'text')&&(p.option||'')===(selected[i].option||'')&&p.anchor===selected[i].anchor&&(!p.owner||p.owner===selected[i].owner))
 })
 if(existing){show(existing.uid);return}
 const uid='mark:range:'+crypto.randomUUID().replaceAll('-','')
 pending.value={uid,parts:selected,n:0,latest:'',preview:''}
 show(uid)
}
function intercept(e:MouseEvent){
 if(e.detail===0||(e.target as Element).closest('.mark-count'))return
 if(!suppress&&(!props.active||!(e.target as Element).closest('.choices button,.paperFigure,.plate')))return
 suppress=false;e.preventDefault();e.stopPropagation()
}
function preventDrag(e:DragEvent){if((e.target as Element).closest(selector))e.preventDefault()}
const resize=new ResizeObserver(schedule)
const changes=new MutationObserver(list=>{if(list.some(m=>!host.value?.contains(m.target)))schedule()})
watch(()=>props.active,active=>{if(!active)changeMode(0);schedule()})
watch(current,()=>{editing.value=false;notice.value='';schedule()})
watch(touch,enabled=>paper.classList.toggle('touch-select',enabled))
onMounted(()=>{
 paper=host.value!.parentElement!
 resize.observe(paper);changes.observe(paper,{childList:true,subtree:true,attributes:true,attributeFilter:['style','src']})
 paper.addEventListener('dragstart',preventDrag,true)
 paper.addEventListener('pointerdown',begin,true);paper.addEventListener('pointermove',move,true)
 paper.addEventListener('pointerup',end,true);paper.addEventListener('pointercancel',end,true)
 paper.addEventListener('click',intercept,true);paper.addEventListener('load',schedule,true)
 load()
})
onUnmounted(()=>{
 resize.disconnect();changes.disconnect();cancelAnimationFrame(frame)
 cancel();paper.removeEventListener('dragstart',preventDrag,true)
 paper.removeEventListener('pointerdown',begin,true);paper.removeEventListener('pointermove',move,true)
 paper.removeEventListener('pointerup',end,true);paper.removeEventListener('pointercancel',end,true)
 paper.removeEventListener('click',intercept,true);paper.removeEventListener('load',schedule,true)
})
const style=(v:Box)=>({left:v.left+'px',top:v.top+'px',width:v.width+'px',height:v.height+'px'})
</script>
<template>
<div ref="host" class="paper-marks">
<button v-for="(v,i) in boxes" :key="i" class="paper-mark" :class="{selected:current===v.uid}" :style="style(v)" aria-label="打开批注" :title="marks.find(m=>m.uid===v.uid)?.preview||'查看批注'" @click.stop="show(v.uid)"/>
<div v-for="(v,i) in picked" :key="'pick'+i" class="paper-mark picked-block" :style="style(v)"/>
<div v-for="(v,i) in draft" :key="'draft'+i" class="paper-mark draft" :style="style(v)"/>
<MarkCounts :pins="pins" @open="show"/>
<Teleport v-if="active" to="#mark-panel">
<div class="mark-editor" ref="editor">
<div class="line"><strong>行间批注 · {{list.length}}</strong><i/><button aria-label="关闭批注" @click="emit('done')"><X/></button></div>
<div class="mode-tabs"><button v-for="(m,i) in modes" :key="m" :aria-pressed="mode===i" @click="changeMode(i)">{{m}}</button></div>
<div v-if="mode===1&&chosen.length" class="block-bar"><button @click="chosen=[];schedule()">清空</button><button class="primary" @click="commit(chosen)">合并选取 · {{chosen.length}}</button></div>
<button v-if="error" @click="load">{{error}} · 重试</button>
<template v-if="current">
<button class="accent" @click="current=''">‹ 全卷批注</button>
<button class="mark-location" @click="visit(current)">{{source(current)?.label}} · {{entries.get(current)?.n||0}} 条 · 定位原文</button>
<div class="quoted-range"><ExcerptView :parts="parts(current)" :geometry="geometry"/></div>
<div v-if="!editing" class="block-bar">
<button class="soft" @click="edit">{{entries.get(current)?.on_back!=null?'编辑卡片':'制作卡片'}}</button>
<a v-if="entries.get(current)?.on_back!=null" :href="'#review/all/free/'+current">查看卡片</a></div>
<form v-else class="make-card" @submit.prevent="saveCard">
<label>摘录位置<select v-model="onBack"><option :value="false">正面</option><option :value="true">背面</option></select></label>
<textarea v-model="prompt" maxlength="4000" aria-label="卡片问题" :placeholder="onBack?'正面问题（必填）':'正面提示（选填）'"/>
<textarea v-model="response" maxlength="6000" aria-label="卡片答案" :placeholder="onBack?'背面补充（选填）':'背面答案（必填）'"/>
<div class="block-bar"><button type="button" @click="editing=false">取消</button><button class="primary" :disabled="saving||!(onBack?prompt:response).trim()">保存卡片</button></div>
</form>
<p v-if="notice" role="status">{{notice}}</p>
<Thread v-if="!editing" :parts="entries.get(current)?.parts" :key="current" :uid="current" @saved="load"/>
</template>
<template v-else>
<p>{{['拖选字符，可连续跨段。点按选中整段。','点选多个段落或选项，或拖选连续的块。再次点按可取消。','按住鼠标左键拖出矩形，松开后批注或制卡。'][mode]}}</p>
<button class="soft finger" @click="touch=!touch">{{touch?'取消划选':'用手指划选'}}</button>
<button v-for="m in list" :key="m.uid" class="mark-link" @click="visit(m.uid)">
<b>{{source(m.uid)?.label}} · {{m.on_back!=null?'卡片 · ':''}}{{m.n}} 条</b>
<ExcerptView :parts="parts(m.uid)" :geometry="geometry" compact/>
<span>{{m.preview||m.response||'手写照片'}}</span><time>{{stamp(m.latest)}}</time>
</button>
</template>
</div>
</Teleport>
</div>
</template>
<style>
.study .paper{position:relative}
.study .mark-toggle[aria-pressed=true]{color:var(--focus);background:var(--pale)}
.study .paper :is(.plate,.paperFigure,.plate img){pointer-events:auto;user-select:none;-webkit-user-drag:none}
.study .paper .plate{cursor:text}
.study .paper.touch-select :is(.plate,.paperFigure){touch-action:none}
.study .paper-marks .paper-mark.draft{background:#559eff59;border:none}
.quoted-range{max-height:35vh;overflow:auto;display:grid;gap:7px}
.study .mark-editor .finger{margin:0 0 12px}
@media(pointer:fine){.study .mark-editor .finger{display:none}}
.study .paper-marks{position:absolute;inset:0;pointer-events:none;z-index:2}
.study .paper-marks .paper-mark{position:absolute;padding:0;min-height:0;border:0;background:#f6bb2445;border-bottom:2px solid #d6a133;border-radius:2px;pointer-events:none}
.study .paper-marks .paper-mark:not(.draft){pointer-events:none}
.study .paper-mark.selected{background:#ffbd296e;border-color:#d79000}
.study #mark-panel{order:2;flex:0 0 clamp(290px,25vw,360px);min-height:0;margin:24px 0 24px 12px}
.study .mark-editor{height:100%;overflow:auto;padding:16px;border:1px solid var(--edge);background:var(--paper);border-radius:18px;font-size:14px;overflow-wrap:anywhere}
.study .mark-editor p,.mark-editor time{color:var(--muted);line-height:1.6}
.study .mark-editor .mark-link{display:grid;grid-template-columns:minmax(0,1fr);justify-items:stretch;text-align:left;width:100%;gap:7px;padding:14px 0;border-top:1px solid var(--edge);border-radius:0;white-space:normal}
.mark-editor time{font-size:12px}
.study .mark-editor .mark-location{display:block;font-weight:600;margin:10px 0}
@media(max-width:850px){
 .study .workspace:has(.marking){flex-direction:column}
 .study #mark-panel{flex:0 0 40%;margin:4px 0;overflow:auto}
}
.study .paper-marks .picked-block{background:#2288ff1a;outline:2px solid var(--focus);border:none;border-radius:7px}
.mode-tabs,.block-bar,.make-card label{display:flex;align-items:center;justify-content:space-between;gap:6px;margin:12px 0}
.mode-tabs{background:var(--wash);padding:4px;border-radius:12px}
.study .mode-tabs button{flex:1;justify-content:center;font-size:14px;border-radius:9px}
.study .mode-tabs button[aria-pressed=true]{background:var(--paper);color:var(--focus);box-shadow:0 1px 4px #0002}
.make-card textarea{width:100%;resize:vertical;min-height:88px;background:var(--wash);border:1px solid var(--edge);border-radius:10px;padding:10px;color:inherit;font:inherit;margin-top:8px}
.study .marking{user-select:none}
.study .marking.touch-select{touch-action:none}
.study .marking .choices button:disabled{pointer-events:auto}
</style>
