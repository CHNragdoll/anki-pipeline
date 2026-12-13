<script setup lang="ts">
import {ref,onMounted,onUnmounted,watch} from 'vue'
import {Palette,ArrowLeftRight,Check} from 'lucide-vue-next'
const skins={glass:'毛玻璃',paper:'纸墨',ocean:'雾蓝'}
const skin=ref(Object.hasOwn(skins,localStorage.skin)?localStorage.skin:'glass')
const swap=ref(localStorage.layout==='practice')
const open=ref(false),host=ref<HTMLElement>()
watch([skin,swap],()=>{
 const root=document.documentElement
 root.dataset.skin=localStorage.skin=skin.value
 root.dataset.layout=localStorage.layout=swap.value?'practice':'books'
},{immediate:true})
const travel=ref<number>()
let origin=0,dragging=false
function begin(e:PointerEvent){
 if(e.button!==0||!e.isPrimary)return
 origin=e.clientX
 dragging=false
 const control=e.currentTarget as HTMLElement
 control.setPointerCapture(e.pointerId)
}
function move(e:PointerEvent){
 if(!(e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId))return
 const delta=e.clientX-origin
 if(Math.abs(delta)>3)dragging=true
 if(dragging)travel.value=Math.max(0,Math.min(20,(swap.value?20:0)+delta))
}
function finish(){
 if(travel.value!==undefined)swap.value=travel.value>=10
 travel.value=undefined
}
function toggle(e:MouseEvent){
 if(!dragging||!e.detail)swap.value=!swap.value
 dragging=false
}
function outside(e:Event){if(!host.value?.contains(e.target as Node))open.value=false}
function escape(e:KeyboardEvent){if(e.key==='Escape')open.value=false}
onMounted(()=>{document.addEventListener('pointerdown',outside);document.addEventListener('keydown',escape)})
onUnmounted(()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape)})
</script>
<template>
<div class="appearance" ref="host">
<button aria-label="主题与布局" title="主题与布局" :aria-expanded="open" @click="open=!open"><Palette/></button>
<div v-if="open" class="options">
<strong>外观</strong>
<button v-for="(name,id) in skins" :key="id" :aria-pressed="skin===id" @click="skin=id"><span :class="'sample-'+id"></span>{{name}}<i/><Check v-if="skin===id"/></button>
<button role="switch" :aria-checked="swap" @pointerdown="begin" @pointermove="move" @pointerup="finish" @pointercancel="travel=undefined" @click="toggle"><ArrowLeftRight/>首页练习区居左<i/><b :style="travel===undefined?{}:{'--drag':travel+'px'}" :class="{drag:travel!==undefined}"/></button>
</div></div>
</template>
<style scoped>
.appearance{position:relative}
.options{position:absolute;top:calc(100% + 10px);right:-38px;z-index:20;width:244px;padding:12px;background:var(--paper);border:1px solid var(--edge);border-radius:20px;box-shadow:0 12px 48px #17233d25}
.options strong{font-size:13px;color:var(--muted);margin:8px 10px;display:block}
.options button{width:100%;height:44px;display:flex;gap:10px;font-size:15px}
.options span{width:20px;height:20px;border-radius:50%;box-shadow:inset 0 0 0 1px #0002}
.sample-glass{background:linear-gradient(140deg,#fff,#b7d9ff 56%,#fff)}.sample-paper{background:#ece3cf}.sample-ocean{background:#7098b2}
.options button[role]{margin-top:6px;border-top:1px solid var(--edge);border-radius:0}
.options button[role]{touch-action:pan-y;user-select:none}
.options b{background:#929aaa;width:44px;height:24px;border-radius:14px;padding:2px;transition:background .2s}
.options b:after{content:"";display:block;background:white;width:20px;height:20px;border-radius:50%;transition:transform .32s cubic-bezier(.2,1.4,.4,1);box-shadow:0 1px 4px #0003}
[aria-checked=true] b{background:#32b862}
[aria-checked=true] b:after{transform:translateX(20px)}
@media(max-width:950px){.options{right:-72px}}
.options b.drag:after{transform:translateX(var(--drag)) scale(1.24);transition:none}
.options button[role]:active b:after{background:#fffd;box-shadow:0 3px 10px #11233f40,inset 0 0 2px white}
</style>
