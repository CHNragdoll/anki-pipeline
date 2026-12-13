<script setup lang="ts">
import {computed,ref,onMounted,onUnmounted} from 'vue'
// https://www.shmeea.edu.cn/page/05100/20261208/20739.html
const start=Date.parse('2026-12-19T08:30:00+08:00')
const end=Date.parse('2026-12-21T00:00:00+08:00')
const now=ref(Date.now())
const seconds=computed(()=>Math.max(0,Math.ceil((start-now.value)/1000)))
const days=computed(()=>Math.floor(seconds.value/86400))
const digits=computed(()=>[3600,60,1].map((scale,i)=>String(Math.floor(seconds.value/scale)%(i?60:24)).padStart(2,'0')))
let timer=0
function sync(){
 clearTimeout(timer)
 now.value=Date.now()
 if(!document.hidden&&now.value<end)timer=window.setTimeout(sync,1005-now.value%1000)
}
onMounted(()=>{sync();document.addEventListener('visibilitychange',sync);window.addEventListener('pageshow',sync)})
onUnmounted(()=>{clearTimeout(timer);document.removeEventListener('visibilitychange',sync);window.removeEventListener('pageshow',sync)})
</script>
<template>
<section class="exam-clock" role="timer" aria-live="off" :aria-label="seconds?'距 2027 考研初试还有 '+days+' 天 '+digits[0]+' 小时 '+digits[1]+' 分 '+digits[2]+' 秒':now<end?'初试进行中':'初试已结束'">
<div class="when"><span>{{seconds?'距 ':''}}2027 考研初试</span><time datetime="2026-12-19T08:30:00+08:00">12 月 19 日 08:30</time></div>
<div v-if="seconds" class="counter" aria-hidden="true">
<div class="day"><b>{{days}}</b>天</div>
<div class="clockface"><template v-for="(pair,i) in digits" :key="i">
<span v-if="i">:</span>
<div class="pair"><div v-for="(digit,j) in pair" :key="j" class="slot"><Transition name="roll"><span :key="digit">{{digit}}</span></Transition></div></div>
</template></div>
</div>
<b v-else>{{now<end?'初试进行中':'初试已结束'}}</b>
</section>
</template>
<style scoped>
.exam-clock{position:absolute;right:5%;top:50%;transform:translateY(-50%);display:flex;flex-direction:column;align-items:center;gap:6px;text-align:center;font-size:14px;font-weight:600}
.when{display:contents}
time{order:3;color:var(--muted);font-size:12px;font-weight:450}
.day{color:var(--focus);line-height:1.08;margin-bottom:10px}
.day b{font-size:64px;letter-spacing:-.04em;margin-right:6px}
.clockface,.pair{display:flex;align-items:center}
.clockface{gap:4px;font-size:19px;font-weight:600;font-variant-numeric:tabular-nums}
.clockface>span{color:var(--muted);font-size:15px}
.pair{background:var(--wash);border-radius:9px;height:34px;padding:0 7px;box-shadow:inset 0 1px 2px #1225410c,0 1px 0 #ffffff40}
.slot{position:relative;overflow:hidden;width:1ch;height:1.5em;perspective:80px}
.slot span{position:absolute;inset:0;line-height:1.5}
@media(prefers-reduced-motion:no-preference){
 .roll-enter-active,.roll-leave-active{transition:transform .34s cubic-bezier(.2,.68,.3,1),opacity .25s}
 .roll-enter-from{transform:translateY(-85%) rotateX(70deg);opacity:0}
 .roll-leave-to{transform:translateY(85%) rotateX(-70deg);opacity:0}
}
@media(max-width:1080px){
 .exam-clock{position:static;transform:none;order:5;margin-top:18px;padding-top:14px;border-top:1px solid var(--edge);flex-direction:row;justify-content:space-between;text-align:left;gap:2px}
 .when{display:grid;gap:4px}
 .counter{display:flex;align-items:center;gap:10px}
 .day{margin:0;white-space:nowrap}
 .day b{font-size:30px;margin-right:3px}
}
@media(max-width:480px){
 .exam-clock{font-size:12px}
 time{font-size:10px}
 .clockface{font-size:16px;gap:2px}
 .pair{padding:0 4px;height:30px;border-radius:7px}
 .counter{gap:6px}
 .day b{font-size:24px}
}
</style>
