<script setup lang="ts">
import ChapterMap from './ChapterMap.vue'
import {computed,ref,reactive,nextTick} from 'vue'
import {Maximize2, X, Minus, Plus, LocateFixed, BookOpen, Search, Network} from 'lucide-vue-next'
import {rows,pairs} from './calculus.json'

// Stable chapter positions keep the same mental map across visits.
const labels=['函数与极限','导数与微分','中值定理','不定积分','定积分','积分应用','微分方程','多元微分','二重积分','无穷级数','空间几何','多元积分']
const anchors=[[84,101],[205,62],[167,180],[386,55],[467,145],[521,59],[296,124],[270,250],[388,210],[67,246],[158,274],[503,257]]
const palette=['#367f79','#306560','#3f8286','#b37a38','#a46736','#c08f4b','#bc4e37','#576dac','#597ca2','#965f80','#788649','#528064']
const stack:number[]=[], roots:number[]=[]
let group=-1
const nodes=reactive(rows.map((r,i)=>{
 if(r.level===1){roots.push(i);group++}
 const parent=r.level===1?-1:stack[r.level-1]
 stack[r.level]=i
 const [x,y]=anchors[group]
 return {...r,i,parent,group,x,y,label:r.level===1?labels[group]:r.title}
}))
const edges:{a:number,b:number,cross:boolean}[]=[]
const neighbors=nodes.map(()=>new Set<number>())
function link(a:number,b:number,cross=false){
 edges.push({a,b,cross});neighbors[a].add(b);neighbors[b].add(a)
}
for(const n of nodes)if(n.parent>=0)link(n.parent,n.i)
for(const [a,b] of pairs)link(a,b,true)
const siblings=roots.map((_,g)=>nodes.filter(n=>n.group===g))
// Distribute each branch in outline order, then relax collisions and short links.
function settle(){
 for(const [g,branch] of siblings.entries()){
  const [x,y]=anchors[g]
  branch.forEach((n,j)=>{
   const angle=j*2.39996+g
   n.x=x+Math.cos(angle)*Math.sqrt(j)*11
   n.y=y+Math.sin(angle)*Math.sqrt(j)*9
  })
  for(let k=0;k<45;k++)for(const n of branch){
   if(n.level===1)continue
   const p=nodes[n.parent]
   n.x+=(p.x-n.x)*.018;n.y+=(p.y-n.y)*.018
   for(const m of branch){
    const dx=n.x-m.x,dy=n.y-m.y,d=Math.sqrt(dx*dx+dy*dy)
    const min=m.level===1?19:13
    if(d && d<min){n.x+=dx*(min-d)/d*.52;n.y+=dy*(min-d)/d*.52}
   }
   n.x=Math.max(6,Math.min(574,n.x));n.y=Math.max(6,Math.min(314,n.y))
  }
 }
}
settle()
const home=nodes.map(n=>[n.x,n.y])
const dialog=ref<HTMLDialogElement>(),stage=ref<HTMLDivElement>(),canvas=ref<SVGSVGElement>()
const opened=ref(false),selected=ref(0),hover=ref(-1),term=ref(''),zoom=ref(1),x=ref(0),y=ref(0)
const active=computed(()=>nodes[hover.value>=0?hover.value:opened.value?selected.value:-1])
const current=computed(()=>nodes[selected.value])
const matches=computed(()=>nodes.filter(n=>n.title.toLowerCase().includes(term.value.trim().toLowerCase())))
const results=computed(()=>new Set(matches.value.map(n=>n.i)))
const chapterTopics=roots.map((_,g)=>[...new Set(pairs.flat().filter(i=>nodes[i].group===g))])
const related=computed(()=>[...new Set([...neighbors[selected.value],...(current.value.level===1?chapterTopics[current.value.group]:[])])].map(i=>nodes[i]).sort((a,b)=>Number(b.group!==current.value.group)-Number(a.group!==current.value.group)))
const chapterLinks=pairs.map(([a,b])=>[nodes[a].group,nodes[b].group])
const local=ref(true)
const spokes=computed(()=>related.value.slice(0,6).map((n,i,all)=>{
 const angle=Math.PI*2*i/Math.max(2,all.length)
 return {...n,left:50+34*Math.cos(angle),top:50+35*Math.sin(angle)}
}))
function lit(i:number){
 if(term.value.trim())return results.value.has(i)
 const a=active.value
 return !a||i===a.i||neighbors[a.i].has(i)||(a.level===1&&a.group===nodes[i].group)
}
function reset(){
 zoom.value=1;x.value=y.value=0
 nodes.forEach((n,i)=>{[n.x,n.y]=home[i]})
}
function scale(f:number,px=290,py=160){
 const next=Math.max(1,Math.min(6,zoom.value*f))
 x.value=next===1?0:px-(px-x.value)*next/zoom.value
 y.value=next===1?0:py-(py-y.value)*next/zoom.value
 zoom.value=next
}
function choose(i:number,center=false){
 selected.value=i;term.value='';hover.value=-1
 if(!opened.value){opened.value=true;dialog.value?.showModal()}
 if(center||zoom.value>1||nodes[i].level>1){
  zoom.value=Math.max(1.95,zoom.value)
  x.value=290-nodes[i].x*zoom.value;y.value=160-nodes[i].y*zoom.value
 }
 nextTick(()=>stage.value?.parentElement?.querySelector('.entries')?.scrollTo(0,0))
}
function close(){local.value=true;opened.value=false;term.value='';hover.value=-1;reset()}
function point(e:MouseEvent){
 return new DOMPoint(e.clientX,e.clientY).matrixTransform(canvas.value!.getScreenCTM()!.inverse())
}
function wheel(e:WheelEvent){
 if(!opened.value&&!e.ctrlKey)return
 e.preventDefault()
 const p=point(e);scale(Math.exp(-e.deltaY*.002),p.x,p.y)
}
function cancelDrag(){drag=undefined}
let drag:{id:number,i:number,start:DOMPoint,last:DOMPoint,moved:boolean}|undefined
function down(e:PointerEvent){
 if(e.button||!e.isPrimary)return
 const el=(e.target as Element).closest('[data-node]')
 const i=el?Number(el.getAttribute('data-node')):-1
 const p=point(e);drag={id:e.pointerId,i,start:p,last:p,moved:false}
 canvas.value!.setPointerCapture(e.pointerId)
}
function move(e:PointerEvent){
 if(!drag||drag.id!==e.pointerId)return
 const p=point(e)
 if(!drag.moved&&Math.hypot(p.x-drag.start.x,p.y-drag.start.y)<3)return
 drag.moved=true
 const dx=p.x-drag.last.x,dy=p.y-drag.last.y
 drag.last=p
 if(drag.i<0){x.value+=dx;y.value+=dy;return}
 const n=nodes[drag.i]
 for(const m of n.level===1?siblings[n.group]:[n]){m.x+=dx/zoom.value;m.y+=dy/zoom.value}
}
function up(e:PointerEvent){
 if(!drag||drag.id!==e.pointerId)return
 const {i,moved}=drag;drag=undefined
 if(!moved&&i>=0)choose(i)
}
</script>
<template>
<div class="atlas">
 <div class="atlas-title"><Network/><b>高数知识图谱</b><span>12 章 · {{nodes.length}} 个节点</span><button @click="choose(0)">展开<Maximize2/></button></div>
 <ChapterMap v-if="!opened" :labels="labels" :links="chapterLinks" :counts="siblings.map(b=>b.length)" @open="choose(roots[$event])"/>
 <dialog ref="dialog" aria-label="高数知识图谱" @close="close" @keydown.stop>
  <div class="atlas-title"><Network/><b>高等数学复习笔记</b><button class="swap" @click="local=!local">{{local?'显示全图':'聚焦关联'}}</button><button aria-label="关闭图谱" @click="dialog?.close()"><X/></button></div>
  <div class="explorer">
   <div ref="stage" class="stage">
    <div v-if="local" class="orbit" :key="selected">
     <svg aria-hidden="true"><ellipse cx="50%" cy="50%" rx="34%" ry="35%" fill="none" stroke="var(--edge)" stroke-dasharray="2 5"/><line v-for="n in spokes" :key="n.i" x1="50%" y1="50%" :x2="n.left+'%'" :y2="n.top+'%'" :class="{cross:n.group!==current.group}"/></svg>
     <a class="center" :href="'#book/math/'+current.page" target="_blank" rel="noopener"><b>{{current.title}}</b>第 {{current.page}} 页 ↗</a>
     <button v-for="(n,j) in spokes" :key="n.i" :style="{left:n.left+'%',top:n.top+'%',animationDelay:j*45+'ms'}" :class="{across:n.group!==current.group,glow:n.i===hover}" @click="choose(n.i,true)" :title="n.title"><b>{{n.title}}</b><small>第 {{n.page}} 页</small></button>
    </div>
   </div>
   <div class="inspector">
    <label><Search/><input type="search" v-model="term" placeholder="搜索知识点，如泰勒" aria-label="搜索知识点" @keydown.enter="matches.length&&choose(matches[0].i,true)"></label>
    <template v-if="!term.trim()">
     <button class="crumb" @click="choose(roots[current.group])">第 {{current.group+1}} 章 · {{labels[current.group]}}</button>
     <div class="topic">{{current.title}}</div>
     <a class="read" :href="'#book/math/'+current.page" target="_blank" rel="noopener"><BookOpen/>阅读笔记 · 第 {{current.page}} 页 ↗</a>
    </template>
    <div class="sub">{{term.trim()?'搜索结果 · '+matches.length:'关联书签 · '+related.length}}</div>
    <div class="entries">
     <button v-for="n in term.trim()?matches:related" :key="n.id" @click="choose(n.i,true)" @mouseenter="hover=n.i" @mouseleave="hover=-1"><span>{{n.title}}</span><small>{{!term.trim()&&n.group!==current.group?'跨章 · ':''}}{{n.page}} 页</small></button>
     <div v-if="!matches.length">没有匹配的书签，试试「积分」</div>
    </div>
   </div>
  </div>
 </dialog>
 <Teleport v-if="opened&&!local&&stage" :to="stage">
  <div class="map-area">
   <svg ref="canvas" viewBox="0 0 580 320" class="map" aria-label="高数章节关系，可拖动，点击节点查看笔记" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="cancelDrag" @pointerleave="hover=-1" @wheel="wheel">
    <g :transform="'translate('+x+' '+y+') scale('+zoom+')'">
     <line vector-effect="non-scaling-stroke" v-for="({a,b,cross},j) in edges" :key="j" :x1="nodes[a].x" :y1="nodes[a].y" :x2="nodes[b].x" :y2="nodes[b].y" :stroke="cross?'currentColor':palette[nodes[a].group]" :stroke-dasharray="cross?'5 2':undefined" :opacity="lit(a)&&lit(b)?.62:cross&&(lit(a)||lit(b))?.55:.11"/>
     <g v-for="n in nodes" :key="n.id" :transform="'translate('+n.x+' '+n.y+')'" :opacity="lit(n.i)?1:.25" :data-node="n.i" @pointerenter="hover=n.i" @pointerleave="hover=-1">
      <circle :r="(n.level===1?7.8:n.level<=3?3.4:2.05)/Math.sqrt(zoom)" :fill="palette[n.group]"/>
      <circle :r="(n.level===1?11:5.5)/Math.sqrt(zoom)" fill="transparent" :stroke="active?.i===n.i?'currentColor':'none'"/>
     </g>
     <g v-for="i in roots" :key="i" role="button" tabindex="0" :aria-label="nodes[i].title" :data-node="i" @keydown.enter.prevent="choose(i)" @keydown.space.prevent="choose(i)" @pointerenter="hover=i" @pointerleave="hover=-1">
      <text :transform="'translate('+nodes[i].x+' '+(nodes[i].y+24/Math.sqrt(zoom))+') scale('+(1/zoom)+')'" text-anchor="middle">{{nodes[i].label}}</text>
     </g>
     <g v-if="active && active.level>1" pointer-events="none" :transform="'translate('+active.x+' '+active.y+') scale('+(1/zoom)+')'">
      <circle r="10" fill="none" stroke="var(--seal)" stroke-width="2"/>
      <text v-if="opened" y="-16" text-anchor="middle">{{active.title.length>18?active.title.slice(0,17)+'…':active.title}}</text>
     </g>
    </g>
   </svg>
   <div class="hint">{{hover>=0?nodes[hover].title:opened?'拖动平移 · 滚轮缩放 · 虚线为跨章关联':'点击节点，翻到对应笔记'}}</div>
   <div class="controls"><button aria-label="缩小图谱" :disabled="zoom<=1" @click="scale(.8)"><Minus/></button><button aria-label="放大图谱" :disabled="zoom>=6" @click="scale(1.25)"><Plus/></button><button aria-label="复位图谱" @click="reset"><LocateFixed/></button></div>
  </div>
 </Teleport>
</div>
</template>
<style scoped>
.atlas-title .swap{margin-left:8px;background:var(--pale);color:var(--focus);padding:5px 10px}
.orbit{position:relative;height:100%;width:100%;isolation:isolate;background:radial-gradient(ellipse at center,var(--pale),transparent 67%)}
.orbit button:enabled:active{transform:translate(-50%,-50%) scale(.98)}
.orbit svg{pointer-events:none;width:100%;height:100%;position:absolute;inset:0;z-index:-1}
.orbit line{stroke:var(--focus);stroke-width:1.5;opacity:.55}
.orbit .cross{stroke:var(--seal);stroke-dasharray:5 5}
.orbit button,.orbit .center{display:flex;flex-direction:column;align-items:center;justify-content:center;position:absolute;transform:translate(-50%,-50%);text-align:center;width:30%;max-width:224px;white-space:normal;gap:6px;padding:15px 10px;border-radius:14px;background:var(--paper);border:1px solid var(--edge);font-size:15px;line-height:1.45;animation:unfold .42s cubic-bezier(.2,.9,.3,1) backwards}
.orbit b{text-wrap:balance;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden;overflow-wrap:anywhere}
.orbit .center{left:50%;top:50%;background:var(--focus);color:var(--paper);font-size:13px}
.center b{font:700 18px/1.4 var(--song)}
.orbit button.across{border-color:var(--seal);color:var(--seal)}
.orbit button:hover,.orbit .glow{border-color:var(--focus);background:var(--pale)}
@keyframes unfold{from{opacity:.12;left:50%;top:50%}}
@media(prefers-reduced-motion:reduce){.orbit button,.orbit .center{animation:none}}
@media(max-width:800px){.orbit button,.orbit .center{font-size:12px;padding:5px;gap:0;border-radius:8px}.orbit b{font-size:12px;-webkit-line-clamp:2}.orbit small{font-size:10px}}

.atlas{margin:26px 0 16px;color:var(--ink);border-top:1px solid var(--edge);padding-top:9px}
.atlas-title,.controls,.read,.inspector label{display:flex;align-items:center;gap:9px}
.atlas-title b,.topic{font:700 18px/1.4 var(--song)}
.atlas-title>svg{color:var(--seal)}
.atlas-title span,.hint,.sub,small{font-size:12px;color:var(--muted)}
.atlas-title button{margin-left:auto;font-size:13px;padding:5px}
.atlas-title button svg,.controls svg{width:15px;height:15px}
.map-area{position:relative;user-select:none;height:100%;display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:minmax(0,1fr) auto;align-items:center}
.atlas>.map-area{height:auto;grid-template-rows:auto auto}
.map{display:block;grid-column:1/-1;width:100%;height:100%;touch-action:none;cursor:grab}
.atlas>.map-area .map{height:auto;aspect-ratio:580/320;touch-action:pan-y}
.map:active{cursor:grabbing}
.map [data-node]:focus{outline:none}.map [data-node]:focus-visible circle{stroke:var(--focus);stroke-width:2}.map [data-node]{cursor:pointer;transition:opacity .15s}
.map text{font:600 15px sans-serif;stroke:var(--ground);stroke-width:6px;stroke-linejoin:round;paint-order:stroke;fill:var(--ink)}
.map [data-node]:hover text,.map [data-node]:focus text{fill:var(--seal)}
.controls{gap:1px}
.controls button{padding:7px;min-width:34px}
.hint{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
dialog{background:var(--ground);color:inherit;border:1px solid var(--edge);border-radius:16px;padding:20px;width:min(1280px,96vw);height:min(850px,94dvh);max-width:100vw;max-height:100dvh;margin:auto}
dialog::backdrop{background:#0c201e80}
dialog .atlas-title{height:46px;border-bottom:1px solid var(--edge);padding-bottom:10px}
.explorer{display:grid;grid-template-columns:minmax(0,1fr) 320px;grid-template-rows:100%;height:calc(100% - 46px);gap:18px}
.stage{min-height:0;min-width:0}
.inspector{display:flex;flex-direction:column;min-height:0;padding:16px 0 0 18px;border-left:1px solid var(--edge);overflow:auto}
.inspector label{border:1px solid var(--edge);background:var(--paper);padding:9px;border-radius:8px}
.inspector input{font:inherit;color:inherit;background:none;border:0;min-width:0;flex:1}
.crumb{font-size:13px;color:var(--muted);align-self:start;padding:0;margin:12px 0 4px}
.topic{overflow-wrap:anywhere}
.atlas .read{background:var(--focus);color:var(--paper);border-radius:8px;padding:12px;margin:14px 0;justify-content:center;font-size:14px}
.sub{padding:6px 0}
.entries{overflow:auto;flex:1;min-height:80px}
.entries button{white-space:normal;width:100%;justify-content:space-between;text-align:left;border-top:1px solid var(--edge);border-radius:0;padding:11px 5px;line-height:1.5;overflow-wrap:anywhere}
.entries small{white-space:nowrap}
@media(max-width:800px){
 .atlas{margin:16px 0 12px}
 .atlas-title b{font-size:16px}
 .atlas-title{gap:5px}
 .atlas-title span{font-size:11px}
 dialog{width:100vw;height:100dvh;border:0;border-radius:0;padding:12px}
 .explorer{grid-template-columns:100%;grid-template-rows:36% minmax(0,1fr);gap:6px}
 .inspector{border:0;border-top:1px solid var(--edge);padding:10px 0 0}
 .map text{font-size:18px}
 .crumb{margin:4px 0}
 .atlas .read{margin:8px 0}
}
</style>
