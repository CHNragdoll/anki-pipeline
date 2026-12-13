<script setup lang="ts">
import {computed,ref,onMounted,onUnmounted} from 'vue'
const p=withDefaults(defineProps<{uid:string,fontSize?:number,side:string,size:number[],top?:number,end?:number,lines?:number[][]}>(),{top:0,end:1})
const failed=ref(false),host=ref<HTMLElement>(),width=ref(0)
let frame=0
const observer=new ResizeObserver(([entry])=>{
 cancelAnimationFrame(frame)
 if(width.value!==entry.contentRect.width)frame=requestAnimationFrame(()=>{width.value=entry.contentRect.width})
})
onMounted(()=>observer.observe(host.value!))
onUnmounted(()=>{cancelAnimationFrame(frame);observer.disconnect()})
const url=computed(()=>'/api/item/'+p.uid+'/'+p.side+'?v=9'+(p.side==='q'?'&size='+p.size.join('x'):''))
const label=computed(()=>p.side==='a'?'参考答案':p.side==='m'||p.side==='p'?'阅读材料':'题目')
type Piece={para:number,code?:boolean,left:number,top:number,w:number,h:number,x:number,y:number,scale:number}
const layout=computed(()=>{
 const limit=width.value
 if(!p.lines?.length||limit<50)return null
 const [w,h]=p.size
 const font=p.fontSize??(limit<550?16:18)
 const scale=font/(w===700?20:15)
 const pieces:Piece[]=[]
 let x=0,y=0,para=0,row:Piece[]=[]
 function finish(){
  if(!row.length)return
  const height=Math.max(font*1.76,...row.map(v=>v.h))
  for(const part of row){part.top=y+(height-part.h)/2;pieces.push(part)}
  row=[];x=0;y+=height
 }
 for(const [index,line] of p.lines.entries()){
  const [t,b,br,...xs]=line
  const center=(t+b)/2/h
  if(center<p.top||center>=p.end)continue
  if(br===2)para++
  if(br===3){
   finish()
   const s=font/12.75
   y+=8
   pieces.push({para,code:true,left:0,top:y,w:(xs[xs.length-1]-xs[0])*s,h:(b-t)*s,x:xs[0]*s,y:t*s,scale:s})
   y+=(b-t)*s+30
   continue
  }
  if(br===2&&row.length){finish();y+=font*.38}
  // Avoid centering ordinary text beside a tall display, matrix or diagram.
  if(br!==4&&row.some(part=>Math.abs(part.h-(b-t)*scale)>font*1.35))finish()
  if(br===1&&x)x+=font*.28
  // 4 means this source row continues a KaTeX formula on the previous row.
  // Reserve its first fragment before placing the previous row's final token.
  const next=p.lines[index+1]
  const reserve=next?.[2]===4?(next[4]-next[3])*scale:0
  const tail=(xs[xs.length-1]-xs[xs.length-2])*scale
  let j=0
  while(j<xs.length-1){
   let k=j
   while(k+1<xs.length&&(xs[k+1]-xs[j])*scale+x<=limit)k++
   if(reserve>0&&k===xs.length-1&&tail+reserve<=limit&&
      x+(xs[k]-xs[j])*scale+reserve>limit)k--
   if(k===j&&row.length){finish();continue}
   if(k===j)k++
   const span=xs[k]-xs[j]
   if(span<=0){j=k;continue}
   const s=Math.min(scale,limit/span)
   row.push({para,left:x,top:0,w:span*s,h:(b-t)*s,x:xs[j]*s,y:t*s,scale:s})
   x+=span*s;j=k
   if(j<xs.length-1)finish()
  }
 }
 finish()
 return pieces.length?{pieces,height:y}:null
})
</script>
<template>
<div class="plate" ref="host" role="img" :aria-label="label" :style="layout?{height:layout.height+'px'}:{aspectRatio:String(size[0]/(size[1]*(end-top)))}">
<button v-if="failed" @click="failed=false">加载失败，重试</button>
<template v-else-if="layout">
<div v-for="(v,i) in layout.pieces" :key="i" :data-para="v.para" :class="{code:v.code}" :style="{left:v.left+'px',top:v.top+'px',width:v.code?'100%':v.w+'px'}"><span :style="{width:v.w+'px',height:v.h+'px'}"><img :src="url" alt="" decoding="async" loading="lazy" @error="failed=true" :style="{width:size[0]*v.scale+'px',height:size[1]*v.scale+'px',left:-v.x+'px',top:-v.y+'px'}"></span></div>
</template>
<img v-else :src="url" alt="" decoding="async" loading="lazy" @error="failed=true" :style="{width:'100%',top:-100*top/(end-top)+'%'}">
</div>
</template>
<style scoped>
.plate{width:100%;position:relative;overflow:hidden;pointer-events:none}
.plate>div,.plate img{position:absolute;left:0;display:block;max-width:none;overflow:hidden}
.plate span{display:block;position:relative;overflow:hidden}
.plate .code{padding:10px 12px;background:#f6f8fa;border:1px solid #d0d7de;border-radius:5px;overflow-x:auto;pointer-events:auto}
.plate button{pointer-events:auto}
.dark .plate{filter:invert(1) hue-rotate(180deg)}
</style>
