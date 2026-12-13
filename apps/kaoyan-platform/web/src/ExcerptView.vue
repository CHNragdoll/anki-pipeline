<script setup lang="ts">
import {computed} from 'vue'
import Excerpt from './Excerpt.vue'
import MarkExcerpt from './MarkExcerpt.vue'
import type {Part} from './paperSelection'
type Asset={size:number[],lines?:number[][]}
const props=defineProps<{parts:(Part&{geometry?:Asset})[],geometry?:(part:Part)=>Asset|undefined,compact?:boolean}>()
const region=computed(()=>{
 const width=Math.max(...props.parts.map(p=>p.box?p.box[0]+p.box[2]:0))
 const height=Math.max(...props.parts.map(p=>p.box?p.box[1]+p.box[3]:0))
 return {width,height}
})
function crop(p:Part){
 const [l,t,w,h]=p.box!
 const [x,y,r,b]=p.anchor.split(':').slice(3).map(Number)
 return {outer:{left:l/region.value.width*100+'%',top:t/region.value.height*100+'%',width:w/region.value.width*100+'%',height:h/region.value.height*100+'%'},
  inner:{left:-100*x/(r-x)+'%',top:-100*y/(b-y)+'%',width:10000000/(r-x)+'%',height:10000000/(b-y)+'%'}}
}
</script>
<template>
<div v-if="parts[0]&&!parts[0].anchor.startsWith('mark:')" :class="{compact,fragment:parts[0].mode==='rect'&&parts[0].anchor.split(':').length>3}" >
<Excerpt v-for="part in parts" :key="part.anchor" :uid="part.anchor" :crop="part.box" :full="!compact"/>
</div>
<div v-else-if="region.width&&region.height" class="region" :style="{aspectRatio:region.width+'/'+region.height,maxWidth:region.width+'px'}">
<span v-for="(p,i) in parts" :key="i" :style="crop(p).outer"><img :style="crop(p).inner" :src="'/api/item/'+p.anchor.split(':').slice(1,3).join('/')+'?v=9'" alt="框选摘录"/></span>
</div>
<div v-else class="clippings" :class="{compact}">
<template v-for="(p,i) in parts" :key="p.anchor+i+(p.option||'')">
<b v-if="p.option&&p.anchor.endsWith(':0:0:100000:100000')">选项 {{p.option}}</b>
<MarkExcerpt v-else :uid="p.anchor" :geometry="p.geometry||geometry?.(p)" :compact="compact"/>
</template>
</div>
</template>
<style scoped>
.fragment{padding:8px;border-left:2px solid #ca9c41;background:#efbc3512;line-height:1.8}.fragment :deep(.excerpt-svg){display:inline;padding:0;margin:0;border:0;background:none}
.region{position:relative;width:100%;background:white;overflow:hidden}
.region span,.region img{position:absolute;overflow:hidden;max-width:none}
.clippings{display:grid;gap:6px;grid-template-columns:minmax(0,1fr)}
.compact{max-height:144px;overflow:hidden}
</style>
