<script setup lang="ts">
import {ref,computed,onMounted,onUnmounted} from 'vue'
import {Layers3,ArrowRight,Star,ChevronRight} from 'lucide-vue-next'
import Thread from './Thread.vue'
import {stamp,relative,useClock} from './timeline'
const now=useClock(),opened=ref('')
import {api,type RecordItem} from './study'
defineProps<{subjects:Record<string,string>,done:number}>()
type Card=RecordItem & {owner?:string,members?:string[],wrong?:number[],answered_at?:string,due:string,ready:boolean,times:number,last_rating:number,last_seen:string}
const cards=ref<Card[]>([]),loading=ref(true),error=ref(''),subject=ref(''),tab=ref(0),sort=ref('due'),query=ref('')
const group=computed(()=>cards.value.filter(c=>!subject.value||subject.value===c.subject))
const today=computed(()=>stamp(new Date(now.value).toISOString()).slice(0,10))
const forecast=computed(()=>{
 const dates=Array.from({length:7},(_,j)=>{
  const d=new Date(today.value+"T00:00:00+08:00")
  d.setTime(d.getTime()+j*86400000)
  return {key:d.toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'}),label:j===0?'今天':j===1?'明天':d.toLocaleDateString('zh-CN',{weekday:'short',timeZone:'Asia/Shanghai'}),count:0}
 })
 for(const c of group.value){
  const day=new Date(c.due).toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'})
  const item=dates.find(d=>d.key>=day)
  if(item)item.count++
 }
 return dates
})
const tabs=['全部','已到期','最近答错','已订正','星标','有笔记','摘录卡片']
const lists=computed(()=>{const a=group.value;return [a,a.filter(c=>Date.parse(c.due)<=now.value),a.filter(c=>c.correct===false),a.filter(c=>c.correct===true),a.filter(c=>c.star),a.filter(c=>c.note),a.filter(c=>c.owner)]})
const shown=computed(()=>{
 const a=lists.value[tab.value].filter(c=>(c.title+' '+(c.note||'')).includes(query.value.trim()))
 if(sort.value==='recent')a.sort((x,y)=>Date.parse(y.last_seen||'1970')-Date.parse(x.last_seen||'1970'))
 if(sort.value==='year')a.sort((x,y)=>y.year-x.year)
 if(sort.value==='hard')a.sort((x,y)=>(x.last_rating||5)-(y.last_rating||5))
 return a
})
function free(id:string){
 const ids=shown.value.map(c=>c.uid)
 sessionStorage.setItem('recall-preview',JSON.stringify(ids))
 location.hash='review/all/free/'+id
}

async function load(){
 try{cards.value=await api('review-library');error.value=''}catch(e){error.value=(e as Error).message}finally{loading.value=false}
}
let timer=0
onMounted(()=>{load();timer=window.setInterval(()=>{if(!document.hidden)load()},30000)})
onUnmounted(()=>clearInterval(timer))
</script>
<template>
<section class="recap">
<div class="line"><h1>错题本</h1><i/><select v-model="subject" aria-label="筛选科目"><option value="">全部科目</option><option value="math">高数笔记</option><option v-for="(name,id) in subjects" :value="id">{{name}}</option></select></div>
<p v-if="loading">正在读取复习计划…</p>
<p v-else-if="error">{{error}} <button @click="load">重试</button></p>
<template v-else>
<div class="plan">
<Layers3 class="layers"/>
<div><h2>{{lists[1].length?'待复习 '+lists[1].length+' 张':group.length?'当前没有到期卡片':'暂无复习卡片'}}</h2>
<p>{{subject?subjects[subject]:'全部科目'}} · 共 {{group.length}} 张<span v-if="!subject">　今日已评 {{done}} 次</span></p>
<small v-if="group.length&&!lists[1].length">下次复习 {{stamp(group[0].due)}} · {{relative(group[0].due,now)}}</small></div>
<a v-if="lists[1].length" class="primary" :href="'#review/'+(subject||'all')">开始复习 <ArrowRight/></a>
<a v-else-if="!group.length" class="primary" href="#papers">去练习 <ArrowRight/></a>
<button v-else class="soft" @click="load">刷新计划</button>
</div>
<p class="explain">答错或自评待复习的题自动加入。订正后仍按 FSRS 计划复习，自由练习不改变到期时间。</p>
<section class="forecast"><b>未来 7 天复习安排</b>　<span>今天含已到期 {{lists[1].length}} 张</span>
<div><span v-for="day in forecast" :key="day.key" :class="{scheduled:day.count}">{{day.label}}<small>{{day.key.slice(5).replace('-','/')}}</small><b>{{day.count}}</b></span></div></section>
<div class="filters"><button v-for="(t,j) in tabs" :aria-pressed="tab===j" @click="tab=j">{{t}} <small>{{lists[j].length}}</small></button></div>
<div class="options-row">
<input v-model="query" placeholder="搜索年份、题号或笔记" aria-label="搜索复习卡片">
<select v-model="sort" aria-label="排列顺序"><option value="due">到期优先</option><option value="recent">最近复习</option><option value="hard">低分优先</option><option value="year">年份从新到旧</option></select>
<button class="soft" :disabled="!shown.length" @click="free(shown[0].uid)">自由练习 <ChevronRight/></button>
</div>
<template v-for="c in shown" :key="c.uid"><div class="card-entry">
<div><b><Star v-if="c.star" :size="14" fill="currentColor"/> {{c.year?subjects[c.subject]+" · "+c.year+" 年":c.subject==="math"?"高数笔记":"政治笔记"}} · {{c.members?c.title:c.title.split('·').at(-1)}}</b>
<p v-if="c.wrong?.length">答错第 {{c.wrong.join('、')}} 题</p>
<p>{{c.owner?'摘录卡片':c.correct===true?'已订正':'待订正'}}　{{c.times?'复习 '+c.times+' 次 · 上次'+['','重来','困难','良好','简单'][c.last_rating]:'尚未评分'}}</p>
<p v-if="c.answered_at">最近核对　{{stamp(c.answered_at)}}</p>
<p v-if="c.last_seen">上次复习　{{stamp(c.last_seen)}}</p>
<p v-if="c.note" class="excerpt">{{c.note}}</p></div>
<small>计划　{{stamp(c.due)}}<br><strong :class="{late:Date.parse(c.due)<=now}">{{relative(c.due,now)}}</strong></small>
<button @click="opened=opened===c.uid?'':c.uid">{{opened===c.uid?'收起记录':'笔记与记录'}}</button>
<button class="soft" @click="free(c.uid)">查看卡片</button>
<button v-if="c.members" @click="free(c.uid)">整组重做</button><a v-else-if="!c.year" :href="'#book/'+c.owner?.replace(':','/')+'/'+c.uid">定位原文</a><a v-else-if="c.owner" :href="'#work/'+c.subject+'/'+c.year+'/all/'+c.owner+'/'+c.uid">定位原文</a><a v-else :href="'#work/'+c.subject+'/'+c.year+'/one/'+c.uid">重做</a>
</div>
<div v-if="opened===c.uid"><div v-for="(member,index) in c.members||[c.uid]" :key="member"><strong v-if="c.members">第 {{Number(c.title.match(/\d+/)?.[0])+index}} 题</strong><Thread :uid="member" @saved="load"/></div></div></template>
<p v-if="!shown.length" class="nothing">{{group.length?'当前筛选下没有卡片':'练习后，错题和复习记录会出现在这里。'}}</p>
</template>
</section>
</template>
<style scoped>
.recap{max-width:970px;margin:auto}
.recap .plan,.options-row,.filters,.recap .card-entry{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.recap .plan{padding:clamp(16px,3vw,32px);border-radius:22px;background:var(--paper);box-shadow:var(--glaze);margin-top:14px}
.recap .plan a{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:42px;padding:0 18px;border-radius:21px}.recap .plan div,.recap .card-entry div{flex:1;min-width:155px}
.recap .layers{width:48px;height:48px;padding:10px;color:var(--focus);background:var(--pale);border-radius:15px}
.recap h2{font-size:23px;margin:0}
.recap p,.recap small{display:block;font-size:14px;color:var(--muted);margin:6px 0 0;line-height:1.65}
.recap .explain{margin:14px 0 26px}
.forecast{margin:-10px 0 20px;font-size:14px}.forecast div span{padding:10px 0;border-radius:14px}.forecast .scheduled{background:var(--pale);color:var(--focus)}.forecast .scheduled b{color:inherit}.forecast small{font-size:12px;margin:2px 0}.forecast div{background:var(--paper);border-radius:20px;margin-top:12px}.recap .late{color:var(--focus)}.recap time,.recap small{font-variant-numeric:tabular-nums}
.forecast div{display:grid;grid-template-columns:repeat(7,1fr);padding:6px;text-align:center}
.forecast span{color:var(--muted)}.forecast b{display:block;font-size:18px;margin-top:6px;color:var(--ink)}
.recap .filters{gap:5px;border-bottom:1px solid var(--edge);padding-bottom:12px}
.recap .filters button{font-size:14px;padding:7px 11px;border-radius:18px}
.recap .filters small{display:inline;color:inherit;margin:0;font-size:12px}
.recap .filters [aria-pressed=true]{color:var(--focus);background:var(--pale)}
.recap .options-row{margin:18px 0}
.recap input,.recap select{background:var(--paper);color:inherit;border:1px solid var(--edge);border-radius:12px;height:38px;padding:0 12px;font-size:14px}
.recap input{flex:1;min-width:170px}
.recap .card-entry{border-bottom:1px solid var(--edge);padding:20px 0}
.recap .card-entry a,.recap small.accent{color:var(--focus);margin:0}
.recap .excerpt{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.recap .nothing{text-align:center;padding:32px 0}
@media(max-width:640px){.recap .card-entry div,.recap input{flex-basis:100%}.recap .plan a{width:100%}.recap .options-row{gap:7px}.recap .filters button{padding:5px 9px}}
</style>
