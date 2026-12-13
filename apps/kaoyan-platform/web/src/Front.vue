<script setup lang="ts">
import {ref,computed,watch,onMounted,onUnmounted} from 'vue'
import {titles,type Library} from './library'
import {Download,Monitor,BookOpen,Layers3,Sigma,Radical,ChartSpline,Landmark,BookOpenText,Languages,Cpu,BriefcaseBusiness,ChartPie,ArrowRight,ChevronRight,Shuffle,History,Star,BookMarked,NotebookPen,ChevronDown} from 'lucide-vue-next'
import ExamClock from "./ExamClock.vue"
import KnowledgeGraph from "./KnowledgeGraph.vue"
import {stamp,relative} from './timeline'
import {api,type Desk,type Q} from './study'
const props=defineProps<{panel:string,subjects:Record<string,string>,catalog:Record<string,Record<number,number>>,desk:Desk}>()
const emit=defineEmits<{refresh:[],fail:[e:unknown]}>()
const icons:Record<string,unknown>={math1:Sigma,math2:Radical,math3:ChartSpline,politics:Landmark,english1:BookOpenText,english2:Languages,cs408:Cpu,management199:BriefcaseBusiness,economics396:ChartPie}
const papers=computed(()=>Object.entries(props.catalog).flatMap(([s,ys])=>Object.entries(ys).map(([y,n])=>({s,y,n}))))
const years=computed(()=>[...new Set(papers.value.map(r=>r.y))].sort().reverse())
const total=computed(()=>papers.value.reduce((a,r)=>a+r.n,0))
const last=computed(()=>props.desk.drafts[0])
const now=ref(Date.now())
const reviews=computed(()=>props.desk.reviews)
let tick=0
onMounted(()=>{tick=window.setInterval(()=>{
 const prev=now.value
 now.value=Date.now()
 if(Math.floor((prev+28800000)/86400000)!==Math.floor((now.value+28800000)/86400000)||
    (reviews.value?.upcoming&&Date.parse(reviews.value.upcoming)<=now.value))emit('refresh')
},10000)})
onUnmounted(()=>clearInterval(tick))
const year=ref(''),rolling=ref(false)
const list=computed(()=>Object.entries(props.subjects).map(([s,name])=>({s,name,ys:Object.keys(props.catalog[s]||{})})).filter(r=>!year.value||r.ys.includes(year.value)))
const links=computed(()=>[
 {url:'wrong',icon:BookMarked,title:'错题本',n:props.desk.reviews?.total||0,unit:'张'},
 {url:'star',icon:Star,title:'我的收藏',n:props.desk.progress.filter(r=>r.star).length,unit:'题'},
 {url:'notes',icon:NotebookPen,title:'复习笔记',n:props.desk.progress.filter(r=>r.note).length,unit:'条'},
 {url:'history',icon:History,title:'已交试卷',n:props.desk.reports.length,unit:'套'}])
async function shuffle(){
 rolling.value=true
 try{
 let k=Math.floor(Math.random()*total.value)
 for(const r of papers.value){
  if(k<r.n){
   const page:Q[]=await api('drill/'+r.s+'/'+r.y)
   if(['','#home'].includes(location.hash))location.hash='work/'+r.s+'/'+r.y+'/one/'+page[k].id
   break
  }
  k-=r.n
 }
 }catch(e){emit('fail',e)}finally{rolling.value=false}
}
const notes=ref<Library>({}),positions=ref<Record<string,number>>({}),failed=ref(false)
async function library(){
 try{
  const [index,state]=await Promise.all([api('notes'),api('state')])
  notes.value=index
  failed.value=!notes.value.math||!notes.value.politics
  positions.value=Object.fromEntries(state.reading.filter((r:{book:string})=>r.book.startsWith('notes-')&&r.book!=='notes-math').map((r:{book:string,page:number})=>[r.book==='notes-math-review'?'math':r.book.slice(6),r.page]))
 }catch{failed.value=true}
}
watch(()=>props.panel,()=>{
 year.value=''
 if(!notes.value.math)library()
},{immediate:true})
const selected=computed(()=>props.panel==='math'?'math':'politics')
const chapters=computed(()=>notes.value[selected.value]?.toc.filter(([level])=>level===1)||[])
</script>
<template>
<div class="desk-layout" :class="{dashboard:panel==='papers',libraryonly:panel==='resources',topic:panel==='math'||panel==='politics'}">
<template v-if="panel==='papers'">
<div class="tasks">
<div class="today">
<ExamClock/>
<div class="eyeline"><History v-if="last"/>{{last?'上次练习':'考研真题'}} </div>
<h1>{{last?last.yr+' 年 · '+subjects[last.subject]:'历年真题练习'}}</h1>
<div v-if="last" class="meter"><progress :value="last.answered" :max="catalog[last.subject]?.[last.yr]"/>已答 {{last.answered}} / {{catalog[last.subject]?.[last.yr]}} 题</div>
<div v-else class="inventory"><span>{{years.at(-1)}} — {{years[0]}} 年 </span>{{papers.length}} 套试卷 · {{total.toLocaleString()}} 道题</div>
<div class="startline">
<a :href="last?'#work/'+last.subject+'/'+last.yr+'/all':'#papers'">{{last?'继续练习':'开始选卷'}}<ArrowRight/></a>
<button :disabled="rolling" @click="shuffle"><Shuffle/>随机一题</button></div>
</div>
<a href="#review" class="review-cta">
<Layers3/><div><b>今日复习</b><small>FSRS · 已复习 {{reviews?.done||0}} 次</small><small v-if="reviews?.first_due">{{stamp(reviews.first_due)}} · {{relative(reviews.first_due,now)}}</small></div>
<strong v-if="reviews?.due">{{reviews.due}} 张待复习</strong>
<strong v-else>{{reviews?.total?'已完成':'查看计划'}}</strong><ChevronRight/>
</a></div>
<div class="bank">
<div class="heading"><h2>按科目练习</h2><label>{{year?year+' 年':'全部年份'}}<ChevronDown/><select aria-label="按年份查卷" v-model="year"><option value="">全部年份</option><option v-for="y in years" :value="y">{{y}} 年</option></select></label></div>
<div class="courses">
<a v-for="{s,name,ys} in list" :key="s" :data-subject="s" :href="year?'#work/'+s+'/'+year+'/all':'#papers/'+s">
<component :is="icons[s]"/><div><b>{{name}}</b><small>{{year?year+' · '+catalog[s][+year]+' 题':ys[0]+' – '+ys.at(-1)}}</small></div></a>
</div>
<div class="quick"><a v-for="r in links" :href="'#'+r.url" :key="r.url"><component :is="r.icon"/>{{r.title}}<b>{{r.n}}</b></a></div>
</div>
</template>
<div class="reading">
<div class="heading" v-if="panel==='papers'||panel==='resources'"><h2>{{panel==='papers'?'复习书架':'考研资料'}}</h2>
<a v-if="panel==='papers'" href="#home/resources">全部资料 <ChevronRight/></a>
<a v-else href="#papers">历年原卷与详解 <ChevronRight/></a></div>
<a v-else href="#home/resources">‹ 返回考研资料</a>
<div class="editions">
<div v-for="id in (panel==='papers'||panel==='resources'?['math','politics']:[selected])" :key="id" class="edition">
<template v-if="notes[id]">
<a :href="'#book/'+id+'/'+(positions[id]|| (id==='politics'?20:1))" class="booklink">
<img :src="'/api/svg/notes-'+id+'/2027/1'" :alt="titles[id]+'封面'">
<div><b>{{titles[id]}}</b>
<small>{{positions[id]?'已读至第 '+positions[id]+' 页':'共 '+notes[id].total+' 页'}} · {{notes[id].toc.length}} 个书签</small>
<strong>{{positions[id]?'继续阅读':'开始阅读'}} <ArrowRight/></strong></div></a>
<a v-if="panel!==id" :href="'#home/'+id" class="topiclink">{{id==='math'?'数学':'政治'}}专题 <ChevronRight/></a>
</template>
</div></div>
<div class="download-shortcuts" v-if="panel==='papers'||panel==='resources'">
<a href="#downloads"><Download/>PDF 下载</a><a href="#downloads/英语词汇"><BookOpen/>英语红宝书</a><a href="#downloads/客户端"><Monitor/>客户端</a>
</div>
<div v-if="failed||!notes[selected]" role="status">{{failed?'书架读取失败，请刷新重试':'正在读取书架…'}}</div>
</div>
<div v-if="panel==='papers'" class="network"><KnowledgeGraph/></div>
<div v-else-if="panel!=='resources'" class="outline">
<div class="heading"><h2>章节目录</h2><div class="examlinks"><a v-for="id in selected==='math'?['math1','math2','math3']:['politics']" :href="'#papers/'+id">{{subjects[id]}}真题 ↗</a></div></div>
<a v-for="[,title,n] in chapters" class="chapter" :href="'#book/'+selected+'/'+n"><b>{{title}}</b><small>{{n}} 页</small></a>
</div>
</div>
</template>
<style scoped>
.desk-layout{display:grid;grid-template-columns:minmax(0,1.43fr) minmax(0,1fr);gap:28px clamp(26px,4vw,60px);align-items:start}
.desk-layout>div{min-width:0}
.today{position:relative;isolation:isolate;background:#173e36;color:#fffdf3;border-radius:16px;overflow:hidden;padding:32px 36px;grid-area:1/1;align-self:stretch;display:flex;flex-direction:column;justify-content:center}
.today h1{font:800 clamp(30px,3vw,44px)/1.3 var(--song);margin:12px 0;letter-spacing:.025em}
.eyeline,.startline,.meter,.startline a,.heading,.heading a,.heading label,.courses a,.quick,.quick a,.booklink,.booklink strong,.topiclink,.chapter,.examlinks{display:flex;align-items:center;gap:8px}
.eyeline,.meter{color:#d4e5dc;font-size:14px}
.meter progress{width:32%;height:6px;accent-color:#fae2aa}
.startline{margin-top:26px;gap:16px}
.today .startline a{background:#fffaf0;color:#183f32;font-weight:700;padding:12px 20px;border-radius:8px}
.today .startline a:hover{background:#fae2aa}
.today .startline button{color:inherit;background:transparent}
.today .startline button:hover{background:#ffffff1c}
.heading,.chapter{justify-content:space-between}
.heading{border-bottom:1px solid var(--edge);padding-bottom:14px}
.heading h2{margin:0;font:800 23px var(--song)}
.heading label,.heading a,.topiclink,.examlinks{font-size:14px;color:var(--focus);position:relative}
.heading select{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%}
.heading label:focus-within{outline:2px solid}
.courses{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:18px 0 24px}
.courses a{background:var(--paper);border:1px solid var(--edge);border-radius:10px;padding:16px 10px;gap:12px}
.courses a>svg{width:25px;height:25px;margin-left:5px}
.courses a{--course-color:var(--accent-pdf);--course-hover:var(--fill-pdf)}
.dark .courses a{--course-color:color-mix(in srgb,var(--accent-pdf) 38%,var(--fill-pdf));--course-hover:color-mix(in srgb,var(--accent-pdf) 30%,var(--paper))}
.courses a :is(svg,b){color:var(--course-color)}
.courses a:is(:hover,:focus-visible){border-color:var(--course-color);background:var(--course-hover)}
.desk-layout small{display:block;font-size:13px;color:var(--muted);margin-top:5px}
.quick{justify-content:space-between;border-block:1px solid var(--edge);padding:18px 0;font-size:14px;flex-wrap:wrap}
.quick b,.booklink strong{color:var(--focus)}
.reading{grid-area:1/2}
.edition{position:relative}
.edition+.edition{border-top:1px solid var(--edge)}
.booklink{gap:20px;padding:14px 0}
.booklink img{width:75px;aspect-ratio:1/1.414;box-shadow:0 3px 9px #25140026;background:white}
.booklink b{font:750 19px var(--song)}
.booklink strong{font-size:14px;margin-top:14px}
.edition .topiclink{position:absolute;bottom:26px;right:0;gap:1px;color:var(--muted)}
.desk-layout :is(.heading a,.topiclink,.booklink,.quick a,.chapter):hover{color:var(--seal)}
.network :deep(.atlas){margin:0}
.libraryonly{display:block}
.libraryonly .editions{display:grid;grid-template-columns:1fr 1fr;gap:30px;margin-top:28px}
.libraryonly .edition,.topic .edition{background:var(--paper);padding:20px 28px;border:1px solid var(--edge);border-radius:12px}
.libraryonly .booklink img,.topic .booklink img{width:32%}
.libraryonly .booklink b,.topic .booklink b{font-size:clamp(19px,1.8vw,26px)}
.libraryonly .topiclink{position:static;border-top:1px solid var(--edge);padding-top:14px;margin-top:8px;justify-content:space-between}
.topic{grid-template-columns:2fr 3fr}
.topic .reading{grid-area:1/1}
.topic .edition{margin-top:20px}
.chapter{padding:16px 0;border-bottom:1px solid var(--edge)}
.chapter small{white-space:nowrap}
@media(max-width:1000px){.courses a{flex-direction:column;text-align:center;gap:6px}.edition .topiclink{font-size:12px}.booklink{gap:10px}.booklink img{width:60px}.booklink b{font-size:17px}.edition .topiclink{bottom:17px}.libraryonly .editions{grid-template-columns:1fr}}
@media(max-width:800px){
.desk-layout{display:flex;flex-direction:column;gap:24px}
.desk-layout>div{width:100%}
.today{padding:24px 20px}
.startline{margin-top:20px}
.bank{order:2}.network{order:3}
.courses{gap:6px;margin:12px 0}.courses a{padding:12px 2px;font-size:14px}
.courses small{font-size:12px}
.quick{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.quick b{margin-left:auto;margin-right:12px}
.libraryonly .edition,.topic .edition{padding:12px 16px}
.heading{flex-wrap:wrap;padding-bottom:10px}.heading h2{font-size:20px}
.libraryonly .editions{gap:16px;margin-top:16px}
}
</style>