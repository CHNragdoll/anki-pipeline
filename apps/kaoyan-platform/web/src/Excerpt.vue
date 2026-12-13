<script lang="ts">
import {request} from './session'
const loading=new Map<string,Promise<HTMLElement>>()
function source(url:string){
 if(!loading.has(url)){
  const pending=request(url).then(async r=>{
   if(!r.ok)throw Error()
   const root=document.createElement('div')
   root.innerHTML=await r.text()
   return root
  }).catch(e=>{loading.delete(url);throw e})
  loading.set(url,pending)
  if(loading.size>4)loading.delete(loading.keys().next().value!)
 }
 return loading.get(url)!
}
</script>
<script setup lang="ts">
import {onMounted,onBeforeUnmount,ref} from 'vue'
import {blockSelector,units,slices} from './selection'
const props=defineProps<{uid:string}>()
const box=ref<HTMLElement>()
let observer:IntersectionObserver
async function show(){
 const [vol,page,block,range]=props.uid.split(':')
 if(block==='0')return
 const leaf=document.querySelector('[data-leaf="'+page+'"] .political-flow')
 try{
  const root=leaf||await source('/api/political/'+(vol==='math'?'math/':'')+page)
  if(!box.value)return
  const target=root.querySelectorAll(blockSelector)[Number(block)-1]
  if(!target)return
  const pieces=range?slices(units(root),props.uid):units(target).map(el=>({el,left:0,right:100}))
  let width=0
  for(const {el,left,right} of pieces){
   if(width>48){box.value.append('…');break}
   if(el.tagName!=='svg')continue
   const clone=el.cloneNode(true) as SVGSVGElement
   const [x,y,w,h]=clone.getAttribute('viewBox')!.split(/\s+/).map(Number)
   const fraction=(right-left)/100
   clone.setAttribute('viewBox',[x+w*left/100,y,w*fraction,h].join(' '))
   const size=parseFloat(clone.style.width)*fraction
   clone.style.cssText='width:'+size+'em;max-width:100%;height:auto;vertical-align:middle;overflow:hidden;fill:currentColor'
   clone.removeAttribute('data-marks')
   box.value.append(clone)
   width+=size
  }
 }catch{/* The comment remains accessible when the source is offline. */}
}
onMounted(()=>{
 observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){observer.disconnect();show()}})
 observer.observe(box.value!)
})
onBeforeUnmount(()=>observer.disconnect())
</script>
<template><span class="excerpt-svg" ref="box"/></template>
<style scoped>
.excerpt-svg{display:block;padding:5px 9px;border-left:2px solid #ca9c41;line-height:1.7;color:var(--ink);background:#efbc3512;border-radius:0 6px 6px 0;margin:8px 0;max-height:9em;overflow:auto;font-size:14px}
.excerpt-svg:empty{height:1px;padding:0;margin:0;border:0}.dark .excerpt-svg :deep(.math-run svg){filter:invert(1)}
</style>
