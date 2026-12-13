<script setup lang="ts">
import {ref,computed,onMounted,onUnmounted} from 'vue'
import {Pause,Play,ArrowUpRight} from 'lucide-vue-next'
const props=defineProps<{labels:string[],links:number[][],counts:number[]}>()
const emit=defineEmits<{open:[chapter:number]}>()
// Arrange analysis on the left and geometry on the right, with differentiation as the bridge.
const anchors=[[62,93],[195,66],[150,166],[401,42],[300,104],[461,132],[295,265],[258,196],[488,231],[60,240],[190,268],[381,204]]
const symbols=['lim','f′','ξ','∫','∫ₐᵇ','A','y′','∂','∬','Σ','π','∭']
const reduced=matchMedia('(prefers-reduced-motion: reduce)')
const paused=ref(reduced.matches),over=ref(-1),svg=ref<SVGSVGElement>()
const links=computed(()=>[...new Set(props.links.map(([a,b])=>Math.min(a,b)*12+Math.max(a,b)))].map(k=>[Math.floor(k/12),k%12]))
const active=computed(()=>over.value<0?1:over.value)
const near=(i:number)=>links.value.some(e=>e.includes(active.value)&&e.includes(i))
const pts=ref(anchors.map(([x,y])=>({x,y,vx:0,vy:0})))
function curve(a:number,b:number){
 const s=pts.value[a],t=pts.value[b],k=(a+b)%2?.14:-.14
 return 'M'+s.x+' '+s.y+' Q'+((s.x+t.x)/2+(s.y-t.y)*k)+' '+((s.y+t.y)/2+(t.x-s.x)*k)+' '+t.x+' '+t.y
}
let drag:{i:number,x:number,y:number,id:number,moving:boolean}|undefined
let frame=0,last=0,phase=0,visible=true,obs:IntersectionObserver
function tick(t:number){
 frame=requestAnimationFrame(tick)
 if(!visible||t-last<30)return
 last=t
 if(!paused.value)phase+=.035
 let pullX=0,pullY=0
 if(drag){
  const p=pts.value[drag.i]
  pullX=p.x-anchors[drag.i][0];pullY=p.y-anchors[drag.i][1]
 }
 pts.value.forEach((p,i)=>{
  if(i===drag?.i)return
  const pull=drag&&near(i)?.2:0
  const amp=paused.value||over.value===i?0:5
  const dx=anchors[i][0]+amp*Math.sin(phase+i*7)+pull*pullX-p.x
  const dy=anchors[i][1]+amp*Math.cos(phase*.82+i*3)+pull*pullY-p.y
  if(Math.abs(dx)+Math.abs(dy)+Math.abs(p.vx)+Math.abs(p.vy)<.025)return
  p.vx=(p.vx+dx*.14)*.76;p.vy=(p.vy+dy*.14)*.76
  p.x+=p.vx;p.y+=p.vy
 })
}
onMounted(()=>{
 obs=new IntersectionObserver(([e])=>visible=e.isIntersecting)
 obs.observe(svg.value!);frame=requestAnimationFrame(tick)
})
onUnmounted(()=>{cancelAnimationFrame(frame);obs.disconnect()})
function down(e:PointerEvent,i:number){
 if(!e.isPrimary||e.button)return
 over.value=i;drag={i,x:e.clientX,y:e.clientY,id:e.pointerId,moving:false}
 ;(e.currentTarget as Element).setPointerCapture(e.pointerId)
}
function move(e:PointerEvent){
 if(!drag||drag.id!==e.pointerId)return
 if(!drag.moving&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)return
 drag.moving=true
 const q=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.value!.getScreenCTM()!.inverse())
 const p=pts.value[drag.i]
 p.x=Math.max(50,Math.min(490,q.x));p.y=Math.max(25,Math.min(275,q.y))
}
function cancel(){drag=undefined;over.value=-1}
function click(i:number,e:MouseEvent){
 if(!drag?.moving||e.detail===0)emit('open',i)
 cancel()
}
</script>
<template>
<div class="constellation" :class="{paused}">
 <svg ref="svg" class="sky" viewBox="0 0 540 326" aria-label="高数十二章关联图" @pointermove="move" @pointercancel="cancel">
  <g v-for="([a,b],j) in links" :key="j" :class="{trail:a===active||b===active}">
   <path :d="curve(a,b)" class="arc"/>
   <path v-if="a===active||b===active" :d="curve(a,b)" class="stream" pathLength="100" :style="{animationDelay:-j*.57+'s',animationDirection:a===active?'normal':'reverse'}"/>
  </g>
  <g v-for="(p,i) in pts" :key="i" :transform="'translate('+p.x+' '+p.y+')'" class="hub" :class="{hot:active===i,quiet:over>=0&&!near(i)}" tabindex="0" role="button" :aria-label="labels[i]"
    @pointerenter="over=i" @pointerleave="!drag && (over=-1)" @focus="over=i" @blur="over=-1" @pointerdown="down($event,i)" @click="click(i,$event)" @keydown.enter.prevent="emit('open',i)" @keydown.space.prevent="emit('open',i)">
   <circle r="31" fill="transparent"/>
   <circle class="wave" r="23"/>
   <circle class="core" :r="14+Math.sqrt(counts[i])*.62"/>
   <text class="symbol" y="6">{{symbols[i]}}</text>
   <text class="name" y="39">{{labels[i]}}</text>
  </g>
 </svg>
 <div class="foot">
  <button :aria-label="paused?'播放图谱动画':'暂停图谱动画'" @click="paused=!paused"><Play v-if="paused"/><Pause v-else/></button>
  <span>{{over>=0?counts[over]+' 个书签 · '+links.filter(e=>e.includes(over)).length+' 个关联章节':'拖动章节，查看关联'}}</span>
  <button @click="emit('open',active)">探索{{labels[active]}}<ArrowUpRight/></button>
 </div>
</div>
</template>
<style scoped>
.sky{display:block;width:100%;height:auto;overflow:visible;user-select:none;margin:5px 0 10px}
.arc,.stream{fill:none;stroke:var(--focus);stroke-width:1.1;opacity:.32}
.trail .arc{stroke:var(--seal);opacity:.65;stroke-width:1.5}
.stream{stroke:var(--seal);stroke-width:4;stroke-linecap:round;opacity:1;stroke-dasharray:.5 99.5;animation:flow 3s linear infinite}
@keyframes flow{to{stroke-dashoffset:-100}}
.hub{cursor:pointer;touch-action:none;-webkit-tap-highlight-color:transparent;color:var(--focus);transition:opacity .2s}
.sky .hub:focus{outline:none}
.sky .hub:focus-visible:not(:active) .wave{animation:none;opacity:.8;stroke-width:1.8;transform:scale(1.22)}
.hub:active{cursor:grabbing}
.hub.quiet{opacity:.46}
.hub.hot{color:var(--seal)}
.core{fill:var(--ground);stroke:currentColor;stroke-width:1.55;transition:transform .25s,fill .2s}
.hot .core{fill:currentColor;transform:scale(1.17)}
.wave{fill:none;stroke:currentColor;opacity:0}
.hot .wave{animation:ripple 2.6s ease-out infinite}
@keyframes ripple{from{opacity:.55}to{opacity:0;transform:scale(1.65)}}
.paused .wave,.paused .stream{animation-play-state:paused}
.sky text{text-anchor:middle}
.symbol{font:italic 20px Georgia,serif;fill:currentColor}
.hot .symbol{fill:var(--ground)}
.name{font:650 15px var(--song);fill:var(--ink);paint-order:stroke;stroke:var(--ground);stroke-width:6px;stroke-linejoin:round}
.hot .name{fill:currentColor}
.foot{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:12px}
.foot button{padding:4px 7px;font-size:13px}
.foot button:last-child{margin-left:auto;color:var(--focus)}
.foot svg{width:15px;height:15px}
@media(max-width:800px){.name{font-size:18px}.foot{gap:0}.foot button{padding:4px;font-size:12px}}
</style>
