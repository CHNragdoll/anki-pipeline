<script setup lang="ts">
import {computed} from 'vue'
type Pin={uid:string,left:number,top:number,n:number,card?:boolean}
const props=defineProps<{pins:Pin[]}>()
defineEmits<{open:[uid:string]}>()
const pins=computed(()=>{
 const placed:Pin[]=[]
 // A single selection can span multiple text runs on the first line.
 const corners=new Map<string,Pin>()
 for(const p of props.pins){
  if(!p.n&&!p.card)continue
  const first=corners.get(p.uid)
  if(!first)corners.set(p.uid,{...p})
  else if(Math.abs(first.top-p.top)<5)first.left=Math.max(first.left,p.left)
 }
 for(const p of corners.values()){
  const pin={...p,top:Math.max(0,p.top-16),left:Math.max(0,p.left-9)}
  while(placed.some(q=>Math.abs(q.top-pin.top)<19&&Math.abs(q.left-pin.left)<24)){
   if(pin.left>25)pin.left-=25
   else pin.top+=20
  }
  placed.push(pin)
 }
 return placed
})
</script>
<template>
<button v-for="p in pins" :key="p.uid" class="mark-count" :style="{left:p.left+'px',top:p.top+'px'}"
 :aria-label="p.n?p.n+' 条批注':'查看摘录卡片'" :title="p.n?p.n+' 条批注':'查看摘录卡片'"
 @pointerdown.stop @click.stop="$emit('open',p.uid)">{{p.n||'卡'}}</button>
</template>
<style scoped>
.study button.mark-count{position:absolute;z-index:3;pointer-events:auto;display:grid;place-items:center;min-width:19px;width:auto;min-height:19px;height:19px;padding:0 4px;border-radius:12px;background:var(--pale);color:var(--focus);box-shadow:0 0 0 1px var(--paper);font:700 12px/1 system-ui;cursor:pointer}
</style>
