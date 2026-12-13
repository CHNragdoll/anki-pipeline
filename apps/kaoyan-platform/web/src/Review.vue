<script setup lang="ts">
import {stamp,relative,useClock} from './timeline'
import ZoomControl from "./ZoomControl.vue"
import {ref,onMounted,onUnmounted,computed} from 'vue'
import {ArrowLeft,CalendarClock,CheckCircle2,X} from 'lucide-vue-next'
import EnglishSection from './EnglishSection.vue'
import ExcerptView from './ExcerptView.vue'
import type {Part} from './paperSelection'
import Question from './Question.vue'
import Plate from './Plate.vue'
import Stopwatch from './Stopwatch.vue'
import {api,clock,type Desk,type Q,type Counts} from './study'
const root=ref<HTMLElement>()
const props=defineProps<{desk:Desk,subjects:Record<string,string>}>()
const emit=defineEmits<{saved:[],memo:[q:Q,star:boolean,note:string]}>()
const [,scope,mode,start]=location.hash.slice(1).split('/')
const free=mode==='free'
const ids:string[]=free?JSON.parse(sessionStorage.getItem('recall-preview')||'[]'):[]
if(free&&start&&!ids.includes(start))ids.push(start)
const cursor=ref(Math.max(0,ids.indexOf(start)))
const ratingNames=['','重来','困难','良好','简单']
const time=stamp,now=useClock()
let session=crypto.randomUUID()
const elapsed=ref(0),paused=ref(false),hidden=ref(document.hidden)
let since=0
function syncClock(){
 const tick=performance.now()
 if(since)elapsed.value+=tick-since
 since=queue.value?.q&&!paused.value&&!hidden.value&&!back.value?tick:0
}
function visibility(){hidden.value=document.hidden;syncClock()}
function pause(){paused.value=!paused.value;syncClock()}
function restart(){
 session=crypto.randomUUID()
 back.value=false;paused.value=false;elapsed.value=0;since=0;syncClock()
}
const seconds=computed(()=>Math.floor(elapsed.value/1000))
let ticker=0
async function flip(){
 const card=queue.value
 if(busy.value||!card?.q||back.value)return
 syncClock();since=0;paused.value=true;busy.value=true
 const attempt={token:session,answer:value.value,answers:{...answers.value},seconds:seconds.value}
 try{
  await api((free?'free/':'review-attempt/')+card.q.id,attempt,'POST')
  card.history.unshift({...attempt,reviewed:new Date().toISOString(),kind:free?'自由练习':'复习作答'})
  back.value=true
 }catch{error.value='未能记录本次练习'}
 finally{busy.value=false}
}
function choose(id:string,v:string){
 if(busy.value||back.value)return

 if(queue.value?.group.length){
  if(v)answers.value[id]=v
  else delete answers.value[id]
 }else value.value=v
}
function locationBack(){location.hash="wrong"}
async function step(delta:number){
 if(!free||busy.value||cursor.value+delta<0||cursor.value+delta>=ids.length)return
 if(!back.value&&(value.value||Object.keys(answers.value).length)){
  await flip()
  if(!back.value)return
 }
 cursor.value+=delta
 history.replaceState(null,'','#review/all/free/'+ids[cursor.value])
 next()
}
type Queue={excerpt?:{owner:string,parts:(Part&{geometry?:{size:number[],lines?:number[][]}})[],on_back:boolean,prompt:string,response:string},group:(Q&{key:string})[],due:string,history:{reviewed:string,kind:string,seconds?:number,rating?:number,due?:string,answer?:string,answers?:Record<string,string>}[],counts:Counts,q?:Q,n:number,year:number,subject:string,key:string,revision:number,intervals:number[]}
const queue=ref<Queue>(),value=ref(''),back=ref(false),busy=ref(false),error=ref(''),zoom=ref(''),mag=ref(100)
const answers=ref<Record<string,string>>({})
const zoomItem=ref<Q>()
function enlarge(q:Q,side:string){zoomItem.value=q;zoom.value=side;mag.value=100}
function progress(id:string){return props.desk.progress.find(r=>r.uid===id)}
const record=computed(()=>props.desk.progress.find(r=>r.uid===queue.value?.q?.id))
const result=computed(()=>back.value&&queue.value?{key:queue.value.key,correct:queue.value.key?value.value?value.value.split('').sort().join('')===queue.value.key:null:null}:undefined)
function delay(s:number){return s<3600?Math.ceil(s/60)+' 分钟':s<86400?Math.round(s/3600)+' 小时':Math.round(s/86400)+' 天'}
let timer=0,alive=true
async function next(rating?:number){
 if(busy.value)return
 busy.value=true;error.value=''
 try{
  const cur=queue.value
  if(!free&&rating&&cur?.q)await api('reviews/'+cur.q.id,{rating,seconds:seconds.value,token:session,revision:cur.revision,answer:value.value,answers:answers.value},'POST')
  const params=new URLSearchParams()
  if(scope&&scope!=='all')params.set('subject',scope)
  if(free){params.set('uid',ids[cursor.value]);params.set('free','true')}
  const data:Queue=await api('reviews?'+params)
  root.value?.closest(".scroll")?.scrollTo({top:0,behavior:"instant"});queue.value=data;answers.value={};value.value='';restart()
  if(!free&&alive&&!data.q&&data.counts.upcoming)timer=window.setTimeout(()=>next(),Math.min(60000,Math.max(1500,Date.parse(data.counts.upcoming)-Date.now()+500)))
 }catch(e){error.value=(e as Error).message}
 finally{busy.value=false}
}
function key(e:KeyboardEvent){
 if(document.querySelector("dialog[open],.appearance .options,.links.expanded")||e.altKey||e.metaKey||e.ctrlKey||e.repeat||busy.value||error.value||!queue.value?.q)return
 if(zoom.value){if(e.key==='Escape')zoom.value='';return}
 if(/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName))return
 if(e.code==='Space'&&!back.value&&!(e.target instanceof HTMLButtonElement)){e.preventDefault();flip()}
 else if(free&&['ArrowLeft','ArrowRight'].includes(e.key))step(e.key==='ArrowLeft'?-1:1)
 else if(!free&&back.value&&/^[1-4]$/.test(e.key))next(+e.key)
}
onMounted(()=>{
 ticker=window.setInterval(syncClock,250)
 document.addEventListener('visibilitychange',visibility)
 next();window.addEventListener('keydown',key)})
onUnmounted(()=>{alive=false;clearInterval(ticker);document.removeEventListener('visibilitychange',visibility);clearTimeout(timer);window.removeEventListener('keydown',key)})
</script>
<template>
<div class="recall" ref="root">
<div class="line"><a href="#wrong"><ArrowLeft/> 错题本</a><i/><span v-if="free">自由练习 · 不计入评分</span><span v-else>FSRS · 今日已复习 {{queue?.counts.done||0}} 次</span></div>
<div v-if="error" role="alert">{{error}} <button @click="next()">重新读取</button></div>
<template v-else-if="queue?.q">
<div class="line"><h2>{{queue.year?queue.year+' 年 · '+subjects[queue.subject]:queue.subject==='math'?'高等数学复习笔记':'政治考点背诵笔记'}}</h2><i/><span v-if="free">{{cursor+1}} / {{ids.length}}</span><span v-else>还剩 {{queue.counts.due}} 张</span></div>
<div class="line review-actions">
<a v-if="!queue.year" :href="'#book/'+queue.subject+'/'+(queue.n+1)+'/'+queue.q.id">回到原文</a>
<a v-else :href="'#work/'+queue.subject+'/'+queue.year+'/all/'+(queue.excerpt?queue.excerpt.owner+'/'+queue.q.id:queue.q.id)">回到原卷</a>
<button v-if="free" :disabled="cursor===0||busy" @click="step(-1)">上一张</button>
<button v-if="free" :disabled="cursor===ids.length-1||busy" @click="step(1)">下一张</button>
<Stopwatch label="本次复习" :seconds="seconds" :running="!paused&&!hidden" :readonly="back||busy" @toggle="pause"/>
<button v-if="back" @click="restart">再做一次</button>
</div>
<p class="schedule">计划 {{stamp(queue.due)}} · {{relative(queue.due,now)}}</p>
<div v-if="queue.excerpt" class="box excerpt-card">
<b>摘录卡片 · 第 {{queue.n+1}} {{queue.year?"题":"页"}}</b>
<h3 v-if="queue.excerpt.prompt">{{queue.excerpt.prompt}}</h3>
<ExcerptView v-if="!queue.excerpt.on_back" :parts="queue.excerpt.parts"/>
<textarea v-if="!back" aria-label="我的答案" placeholder="试着回忆答案，也可以直接翻面" maxlength="6000" v-model="value"/>
<template v-else>
<p>我的答案　{{value||'未作答'}}</p>
<b>参考答案</b>
<ExcerptView v-if="queue.excerpt.on_back" :parts="queue.excerpt.parts"/>
<p v-if="queue.excerpt.response">{{queue.excerpt.response}}</p>
</template>
</div>
<div v-else-if="queue.group?.length" class="english-sheet">
<EnglishSection v-if="queue.group[0].full" :section="queue.group[0].full" :n="queue.n" :bilingual="false"/>
<Question v-for="(item,j) in queue.group" :key="item.id" :q="item" :n="queue.n+j" printed
 :value="answers[item.id]||''" :review="false" single recall :flipped="back" :flag="false"
 :note="progress(item.id)?.note||''" :star="!!progress(item.id)?.star"
 :result="back?{key:item.key,correct:answers[item.id]?answers[item.id]===item.key:null}:undefined"
 @select="choose(item.id,$event)" @memo="(s,t)=>emit('memo',item,s,t)"
 @zoom="enlarge(item,$event)" @saved="emit('saved')"/>
</div>
<Question v-else :printed="!!queue.q.full?.writing" @saved="emit('saved')" :key="queue.q.id" :q="queue.q" :n="queue.n" :value="value" :review="false" :single="true" :recall="true" :flipped="back" :flag="false" :note="record?.note||''" :star="!!record?.star" :result="result" @select="choose(queue.q.id,$event)" @memo="(s,t)=>emit('memo',queue!.q!,s,t)" @zoom="enlarge(queue!.q!,$event)"/>
<div class="ratings">
<button v-if="!back" class="primary reveal" @click="flip">显示答案</button>
<button v-else-if="free" class="primary reveal" @click="cursor+1<ids.length?step(1):locationBack()">{{cursor+1<ids.length?'下一张':'结束练习'}}</button>
<template v-else><button v-for="(label,j) in ['重来','困难','良好','简单']" :key="j" :disabled="busy" :title="'快捷键 '+(j+1)" @click="next(j+1)"><b>{{label}}</b>{{delay(queue.intervals[j])}}<small>{{stamp(new Date(now+queue.intervals[j]*1000).toISOString()).slice(5)}}</small></button></template>
</div>
<section class="attempts" aria-label="复习记录">
<h3>复习记录 · {{queue.history.length}} 次</h3>
<div class="attempt-row" v-for="event in queue.history" :key="event.reviewed">
<div class="attempt-head"><time>{{time(event.reviewed)}}</time><span>{{event.rating?ratingNames[event.rating]:event.kind}}</span>
<b v-if="event.seconds!=null">用时 {{clock(event.seconds)}}</b></div>
<p v-if="queue.group.length&&event.answers">我的答案　{{queue.group.map(q=>q.full?.number+' · '+(event.answers?.[q.id]||'未选')).join('　')}}</p>
<p v-else-if="event.answer!=null">我的答案　{{event.answer||'未作答'}}</p>
<small v-if="event.due">下次复习 {{time(event.due)}}</small>
</div>
<p v-if="!queue.history.length">显示答案后，这里会记录本次作答和用时。</p>
</section>
<div v-if="zoom&&zoomItem" class="shade" @click.self="zoom=''"><div class="dialog large"><div class="line"><ZoomControl v-model="mag" :min="50" :max="300" :step="25" label="解析"/><i/><button aria-label="关闭" @click="zoom=''"><X/></button></div><div class="pan"><div :style="{width:mag+'%'}"><img v-if="zoom==='f'" style="width:100%" :src="'/api/item/'+zoomItem.id+'/f?v=9'"><Plate v-else :uid="zoomItem.id" :side="zoom" :size="zoomItem.sizes[zoom]"/></div></div></div></div>
</template>
<div v-else-if="queue" class="empty"><CheckCircle2/><h2>{{queue.counts.total?'到期卡片已复习完':'还没有复习卡片'}}</h2>
<p v-if="queue.counts.upcoming"><CalendarClock/> 下次复习 {{new Date(queue.counts.upcoming).toLocaleString('zh-CN')}}</p>
<p v-else>答错的题和自评「待复习」的题会自动加入。</p><a href="#papers">继续练习 →</a></div>
<p v-else>正在读取复习卡片…</p>
</div>
</template>
<style scoped>
.excerpt-card{display:grid;gap:16px;grid-template-columns:minmax(0,1fr);white-space:pre-wrap;overflow-wrap:anywhere}
.excerpt-card b{color:var(--focus)}
.excerpt-card textarea{min-height:110px;border:1px solid var(--edge);border-radius:12px;background:var(--wash);padding:14px;color:inherit;font:inherit}
.excerpt-card p,.excerpt-card h3{margin:0}
.attempts{margin:24px 0 60px;font-size:14px}
.attempts .attempt-row{border-top:1px solid var(--edge);padding:14px 0}
.attempts .attempt-head{display:flex;align-items:center;flex-wrap:wrap;gap:10px;color:var(--muted);font-variant-numeric:tabular-nums}
.attempts b{margin-left:auto;color:var(--focus)}
.attempts p{white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0}
.attempts small{display:block;color:var(--muted)}

.english-sheet{container-type:inline-size}.review-actions{flex-wrap:wrap;margin-bottom:12px}.recall details{color:var(--muted);font-size:14px}.recall summary{cursor:pointer}
.recall{max-width:860px;margin:auto}.recall .line>a{display:flex;gap:6px;align-items:center;color:var(--focus)}
.ratings{position:sticky;bottom:10px;margin:18px auto 0;display:flex;gap:8px;background:var(--paper);padding:10px;border-radius:20px;box-shadow:0 5px 28px #17344920;border:1px solid var(--edge)}
.ratings button{flex:1;flex-direction:column;gap:3px;padding:10px 2px;font-size:13px;background:var(--wash);border-radius:12px}
.ratings b{font-size:16px;color:var(--focus)}.ratings button:first-child b{color:var(--seal)}
.ratings .reveal{font-size:16px;min-height:50px;background:var(--ink);color:var(--ground)}
</style>

<style scoped>
.schedule{color:var(--muted);font-size:14px}.ratings small{display:block;font-size:11px;font-variant-numeric:tabular-nums;white-space:normal}</style>