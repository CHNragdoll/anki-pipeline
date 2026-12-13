<script setup lang="ts">
import {ref,computed,onBeforeUnmount} from 'vue'
import {Minus,Plus} from 'lucide-vue-next'
const value=defineModel<number>({required:true})
const props=defineProps<{min:number,max:number,step:number,label:string}>()
const percent=computed(()=>100*(value.value-props.min)/(props.max-props.min))
const holding=ref(false)
let frame=0
function drag(e:Event){
 const target=Number((e.target as HTMLInputElement).value)
 cancelAnimationFrame(frame)
 frame=requestAnimationFrame(()=>value.value=target)
}
onBeforeUnmount(()=>cancelAnimationFrame(frame))
</script>
<template>
<div class="zoom-control" :class="{holding}" :style="{'--fill':percent+'%'}">
<button :aria-label="'缩小'+label" :disabled="value<=min" @click="value=Math.max(min,value-step)"><Minus/></button>
<label class="zoom-track">
<input type="range" :aria-label="label+'缩放'" :aria-valuetext="value+'%'" :min="min" :max="max" step="5" :value="value" @input="drag" @pointerdown="holding=true" @lostpointercapture="holding=false" @pointerup="holding=false" @pointercancel="holding=false" @blur="holding=false">
<span aria-hidden="true"></span>
</label>
<button :aria-label="'放大'+label" :disabled="value>=max" @click="value=Math.min(max,value+step)"><Plus/></button>
<button class="zoom-value" aria-label="还原大小" @click="value=100">{{value}}%</button>
</div>
</template>
<style scoped>
.zoom-control{display:flex;align-items:center;gap:2px;min-width:0}
.zoom-value{font-variant-numeric:tabular-nums;min-width:62px}
.zoom-track{position:relative;width:clamp(105px,12vw,176px);height:38px;display:none;align-items:center;margin-inline:5px}
[data-skin=glass] .zoom-track{display:flex}
.zoom-track:before{content:"";position:absolute;left:0;right:0;border-radius:6px;height:5px;background:linear-gradient(to right,var(--focus) var(--fill),color-mix(in srgb,var(--ink) 15%,transparent) var(--fill))}
.zoom-track input{position:absolute;inset:0;opacity:0;cursor:grab;margin:0;width:100%;height:100%;z-index:1;touch-action:pan-y}
.zoom-track span{position:absolute;left:var(--fill);transform:translateX(-50%);pointer-events:none;width:25px;height:19px;background:#fff;border-radius:20px;box-shadow:0 2px 7px #10192930,0 0 1px #28364966;transition:width .24s cubic-bezier(.2,1.5,.4,1),height .24s,background .15s}
.zoom-track:has(input:focus-visible) span{outline:2px solid var(--focus);outline-offset:3px}
.holding span{width:39px;height:29px;background:linear-gradient(150deg,#fff9,#fff1 54%,#fff6);outline:none;box-shadow:var(--glaze);-webkit-backdrop-filter:blur(2px);backdrop-filter:blur(2px)}
.holding span:before{
 content:"";position:absolute;inset:0 2px;
 background:linear-gradient(to right,var(--focus) 50%,color-mix(in srgb,var(--ink) 28%,transparent) 50%);
 clip-path:ellipse(58% 15% at 50% 50%);opacity:.79
}
@media(prefers-reduced-motion:reduce){.zoom-track span{transition:none}}
@media(prefers-reduced-transparency:reduce){.holding span{background:var(--paper)}}
@supports(backdrop-filter:url(#lens)){.holding span{backdrop-filter:url(#lens)}}
@media(max-width:500px){.zoom-track{width:clamp(52px,calc(100vw - 290px),100px)}.zoom-value{min-width:42px}.zoom-control button{padding-inline:4px}}
</style>
