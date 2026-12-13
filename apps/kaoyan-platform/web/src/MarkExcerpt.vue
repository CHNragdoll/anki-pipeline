<script setup lang="ts">
import {ref,computed} from 'vue'
import Plate from './Plate.vue'
const props=defineProps<{uid:string,geometry?:{size:number[],lines?:number[][]},compact?:boolean}>()
const [,id,side,...coords]=props.uid.split(':')
const [x,y,r,b]=coords.map(n=>Number(n)/100000)
// Keep the same line runs as the question and clip only the first and last.
const rows=computed(()=>{
 const g=props.geometry
 if(!g?.lines?.length)return []
 const [w,h]=g.size
 return g.lines.flatMap(([t,end,br,...xs])=>{
  if(end<y*h||t>b*h||xs.length<2)return []
  const l=Math.max(xs[0],t<=y*h?x*w:0)
  const right=Math.min(xs[xs.length-1],end>=b*h?r*w:w)
  if(right<=l)return []
  return [[t,end,br,l,...xs.filter(v=>v>l+.1&&v<right-.1),right]]
 })
})
const ratio=ref(1)
function measure(event:Event){
 const img=event.target as HTMLImageElement
 ratio.value=img.naturalHeight/img.naturalWidth
}
const left=Math.max(0,Math.min(x,r)-.08)
const width=Math.min(1-left,Math.max(.4,Math.abs(r-x)+.16))
</script>
<template>
<span v-if="geometry&&rows.length" class="excerpt flow-excerpt" :class="{compact}">
<Plate :uid="id" :side="side" :size="geometry.size" :lines="rows" :font-size="14"/>
</span>
<span v-else class="excerpt">
<img loading="lazy" alt="批注原文" :src="'/api/item/'+id+'/'+side+'?v=9'" @load="measure"
 :style="{width:100/width+'%',left:-100*left/width+'%',transform:'translateY(-'+(y+b)*50+'%)'}"/>
<span :style="{left:100*(Math.min(x,r)-left)/width+'%',width:100*Math.abs(r-x)/width+'%',height:'max(18px,'+(b-y)*ratio/width*260+'px)'}"/>
</span>
</template>
<style scoped>
.excerpt{display:block;position:relative;overflow:hidden;height:64px;width:100%;background:#fff;border:1px solid var(--edge);border-radius:8px}
.excerpt img{position:absolute;top:50%;max-width:none;height:auto}
.excerpt span{position:absolute;top:50%;transform:translateY(-50%);background:#ffc43155}
.excerpt.flow-excerpt{height:auto;min-width:0;padding:6px 9px;background:color-mix(in srgb,#f4bd25 10%,var(--paper));border-left:3px solid #eab73c}
.excerpt.compact{max-height:96px}
</style>
