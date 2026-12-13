<script setup lang="ts">
import ZoomControl from "./ZoomControl.vue"
import {ref,computed,onMounted,onUnmounted,nextTick} from 'vue'
import {vNavLens} from './navLens'
import Downloads from "./Downloads.vue"
import {Github,BookOpen,ChevronRight,ChevronLeft,Sun,Moon,ArrowRight,LayoutGrid,Flag,Pause,Play,X,Download,LibraryBig,Minus,Plus} from 'lucide-vue-next'
import NoteReader from './NoteReader.vue'
import Front from './Front.vue'
import RecallLibrary from './RecallLibrary.vue'
import Thread from './Thread.vue'
import Review from './Review.vue'
import Appearance from './Appearance.vue'
import Finder from './Finder.vue'
import {Search,PanelTopClose,PanelTopOpen,Menu,ArrowUpDown} from 'lucide-vue-next'
import EnglishSection from './EnglishSection.vue'
import PaperMarks from './PaperMarks.vue'
import Stopwatch from './Stopwatch.vue'
import Question from './Question.vue'
import Plate from './Plate.vue'
import {api,clock,date,score,type Q,type Result,type Desk,type Sheet} from './study'
const mac=/Mac|iPhone|iPad/.test(navigator.platform)
const props=defineProps<{subjects:Record<string,string>,dark:boolean}>()
const emit=defineEmits<{theme:[],read:[s:string,y:number]}>()
const opened=ref(''),marking=ref(false)
const finder=ref(false),menu=ref(false),focusMode=ref(false),reverse=ref(false),onlyDrafts=ref(false)
const pages:Record<string,string>={home:'学习首页',papers:'真题库',resources:'考研资料',downloads:'下载',wrong:'错题本',star:'收藏夹',notes:'笔记',history:'学习记录',guide:'使用指南'}
const catalog=ref<Record<string,Record<number,number>>>({}),desk=ref<Desk>({progress:[],drafts:[],reports:[]})
const panel=ref('papers'),volume=ref(''),start=ref(1)
const route=ref('loading'),subject=ref('math1'),year=ref(2026),items=ref<Q[]>([]),pos=ref(0)
const single=ref(false),review=ref(false),modal=ref(''),filter=ref(''),error=ref(''),saving=ref(''),busy=ref(false)
const choices=ref<Record<string,string>>({}),flags=ref<string[]>([]),results=ref<Record<string,Result>>({}),seconds=ref(0)
const board=ref<HTMLElement>(),z=ref(100),zoom=ref<{q:Q,side:string}>(),reportId=ref(0)
const years=(s:string)=>Object.keys(catalog.value[s]||{}).map(Number).reverse()
const available=computed(()=>{
 const list=years(subject.value).filter(y=>!onlyDrafts.value||draft(subject.value,y))
 return reverse.value?list.reverse():list
})
const records=computed(()=>Object.fromEntries(desk.value.progress.map(r=>[r.uid,r])))
const filtered=computed(()=>desk.value.progress.filter(r=>(!filter.value||r.subject===filter.value)&&(route.value==='wrong'?r.correct===false:route.value==='star'?r.star:r.note)))
const draft=(s:string,y:number)=>desk.value.drafts.find(r=>r.subject===s&&r.yr===y)
const done=computed(()=>items.value.filter(q=>choices.value[q.id]?.trim()).length)
const graded=computed(()=>Object.values(results.value).filter(r=>r.correct===true).length)
const bilingual=ref(false)
const fullPaper=computed(()=>!single.value&&!!items.value[0]?.full)
function locate(event:Event){
 const el=event.target as HTMLSelectElement
 const id=el.value
 el.value=''
 if(id.startsWith('item-'))jump(Number(id.slice(5)))
 else document.getElementById(id)?.scrollIntoView({block:'start'})
}
const reviewPath=ref('')
const visible=computed(()=>items.value.map((q,n)=>({q,n})).filter(x=>!single.value||pos.value===x.n))
const subjectTitle=computed(()=>props.subjects[subject.value])
const url=()=> 'sheet/'+subject.value+'/'+year.value
let version=0, timer=0, interval=0, dirty=false, savingTask:Promise<void>|undefined,epoch=0
function fail(e:unknown){error.value=e instanceof Error?e.message:'操作失败'}
async function refresh(){desk.value=await api('desk')}
function modify(){
 if(review.value||route.value!=='work')return
 dirty=true;saving.value='待保存'
 clearTimeout(timer);timer=window.setTimeout(()=>flush().catch(fail),450)
}
const elapsed=ref<Record<string,number>>({})
const activeQ=ref(''),activePart=ref('')
const segments=computed(()=>items.value.map((q,n)=>{
 const full=q.full
 if(!full?.before.length)return
 const titles=full.before.map(b=>b.title||'').filter(Boolean)
 const text=titles.find(t=>/^Text\s*\d/i.test(t))
 const label=full.kind==='cloze'?'完形填空':text||(/Writing/i.test(titles.join(' '))?'写作 '+titles.at(-1):titles.at(-1))||'阅读材料'
 return {id:'part-'+q.id,label,n,part:true}
}))
const timed=computed(()=>items.value.flatMap((q,n)=>{
 const part=segments.value[n]
 const rows=part?[part]:[]
 rows.push({id:q.id,label:'第 '+(q.full?.number??n+1)+' 题',n,part:false})
 return rows.filter(row=>row.id in elapsed.value)
}))
function toggleTime(id:string){
 if(review.value)return
 const active=id.startsWith('part-')?activePart:activeQ
 elapsed.value[id]??=0
 active.value=active.value===id?'':id
 modify()
}
function locateTime(row:{part:boolean,n:number}){
 if(!row.part){jump(row.n);return}
 single.value=false;modal.value=''
 nextTick(()=>document.getElementById('section-'+row.n)?.scrollIntoView({block:'start'}))
}
function payload(){return {elapsed:elapsed.value,choices:choices.value,flags:flags.value,seconds:seconds.value,position:pos.value,version}}
async function flush(){
 clearTimeout(timer)
 if(savingTask)await savingTask
 if(!dirty)return
 dirty=false;saving.value='保存中'
 savingTask=api(url(),payload()).then(r=>{version=r.version;saving.value='已保存'}).catch(e=>{dirty=true;saving.value='保存失败';throw e}).finally(()=>savingTask=undefined)
 await savingTask
 if(dirty)await flush()
}
async function load(){
 menu.value=false;finder.value=false;onlyDrafts.value=false
 const token=++epoch
 try{
 busy.value=true;if(activeQ.value||activePart.value)modify();await flush();activeQ.value='';activePart.value=''
 const [page,s,y,mode,target]=location.hash.slice(1).split('/')
 if(page==='review')reviewPath.value=location.hash
 if(page==='resources'){location.replace('#home/resources');return}
 const data:Desk=await api('desk')
 if(token!==epoch)return
 desk.value=data;modal.value='';error.value='';filter.value=''
 subject.value=Object.hasOwn(catalog.value,s)?s:'math1'
 year.value=years(subject.value).includes(+y)?+y:years(subject.value)[0]
 panel.value=page==='home'&&['resources','math','politics'].includes(s)?s:'papers'
 if(page==='book'&&['politics','math'].includes(s)){
  volume.value=s;start.value=Number(y)||1;route.value='book';return
 }
 if(page!=='work'){focusMode.value=false;route.value=page==='review'||Object.hasOwn(pages,page)?page:'home';return}
 const [a,d]:[Q[],Sheet|null]=await Promise.all([api('drill/'+subject.value+'/'+year.value),api(mode==='report'?'report/'+Number(target):url())])
 if(token!==epoch)return
 if(d&&(d.subject!==subject.value||d.yr!==year.value))throw Error('试卷与记录不匹配')
 marking.value=false;activeQ.value='';activePart.value='';elapsed.value=d?.elapsed||{}
 bilingual.value=false;items.value=a;choices.value=d?.choices||{};flags.value=d?.flags||[];seconds.value=d?.seconds||0;version=d?.version||0
 single.value=mode==='one';review.value=mode==='report';reportId.value=d?.id||0
 results.value=d?.results||{};saving.value=d?'已保存':'';route.value='work'
 pos.value=Math.max(0,Math.min(a.length-1,(mode==='report'?0:target?a.findIndex(q=>q.id===target):d?.position||0)))

 await nextTick();if(pos.value===0)board.value?.scrollTo(0,0);else jump(pos.value,false)
 }catch(e){fail(e)}finally{if(token===epoch)busy.value=false}
}
function go(path:string){if(location.hash==='#'+path)load();else location.hash=path}
function work(s:string,y:number,mode='all'){go('work/'+s+'/'+y+'/'+mode)}
function jump(n:number,save=true){
 if(!items.value[n])return
 pos.value=n;modal.value=''
 nextTick(()=>document.getElementById('item-'+n)?.scrollIntoView({block:'start'}))
 if(save&&(version||dirty))modify()
}
function toggle(){
 single.value=!single.value
 history.replaceState(null,'','#work/'+subject.value+'/'+year.value+'/'+(review.value?'report/'+reportId.value:single.value?'one':'all'))
 jump(pos.value)
}
function scroll(){
 if(single.value||!board.value||busy.value||!items.value.length||!document.getElementById('item-'+pos.value))return
 const top=board.value.getBoundingClientRect().top+90
 let n=pos.value
 while(n>0&&document.getElementById('item-'+n)!.getBoundingClientRect().top>top)n--
 while(n+1<items.value.length&&document.getElementById('item-'+(n+1))!.getBoundingClientRect().top<=top)n++
 if(n!==pos.value){pos.value=n;if(version||dirty)modify()}
}
function select(q:Q,v:string,n:number){
 if(v.trim())choices.value[q.id]=v;else delete choices.value[q.id]
 pos.value=n;modify()
}
function flag(q:Q){flags.value=flags.value.includes(q.id)?flags.value.filter(x=>x!==q.id):[...flags.value,q.id];modify()}
async function memo(q:Q,star:boolean,note:string){
 try{await api('memo/'+q.id,{star});await refresh()}catch(e){fail(e)}
}
async function grade(q:Q,v:string){
 try{
 const r=await api('check/'+q.id,{choice:v,answer:choices.value[q.id]||''},'POST')
 results.value[q.id]=r;await refresh()
 }catch(e){fail(e)}
}
async function submit(){
 if(busy.value)return
 busy.value=true
 try{await flush();const r=await api(url(),{...payload(),submit:true});activeQ.value='';activePart.value='';modal.value='';work(subject.value,year.value,'report/'+r.id)}
 catch(e){fail(e)}finally{busy.value=false}
}
async function reader(){
 try{await flush();emit('read',subject.value,year.value)}catch(e){fail(e)}
}
function keys(e:KeyboardEvent){
 if(finder.value||document.querySelector(".mark-editor[open]"))return
 if(marking.value&&route.value==="work"){if(e.key==="Escape")marking.value=false;return}
 if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'&&!modal.value){e.preventDefault();finder.value=true;menu.value=false;return}
 if(e.key==='Escape'&&!modal.value){menu.value=false;focusMode.value=false;return}
 if(e.key==='Escape'&&modal.value){modal.value='';return}
 if(route.value!=='work'||menu.value||modal.value||busy.value||e.altKey||e.ctrlKey||e.metaKey||/INPUT|SELECT|TEXTAREA/.test((e.target as Element).tagName))return
 const q=items.value[pos.value],k=e.key.toUpperCase()
 if(!review.value&&!results.value[q.id]&&k.length===1&&q.options.includes(k)){
 const v=choices.value[q.id]||'';select(q,v.includes(k)?v.replace(k,''):q.multi?v+k:k,pos.value)
 }else if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();jump(pos.value+(e.key==='ArrowLeft'?-1:1))}
}
function unload(e:BeforeUnloadEvent){if(dirty||savingTask){e.preventDefault();e.returnValue=''}}
function hide(){
 if(!document.hidden)return
 if(activeQ.value||activePart.value)modify()
 flush().catch(fail)
}
onMounted(async()=>{
 try{catalog.value=await api('drill');window.addEventListener('hashchange',load);await load()}catch(e){fail(e)}
 window.addEventListener('keydown',keys);window.addEventListener('beforeunload',unload);document.addEventListener('visibilitychange',hide)
 interval=window.setInterval(()=>{if(route.value==='work'&&!finder.value&&!busy.value&&!review.value&&!document.hidden&&modal.value!=='pause'){seconds.value++
 for(const id of [activeQ.value,activePart.value])if(id)elapsed.value[id]++
 if((activeQ.value||activePart.value)?seconds.value%5===0:seconds.value%30===0&&version)modify()}},1000)
})
onUnmounted(()=>{clearInterval(interval);clearTimeout(timer);window.removeEventListener('hashchange',load);window.removeEventListener('keydown',keys);window.removeEventListener('beforeunload',unload);document.removeEventListener('visibilitychange',hide)})
function download(){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(desk.value,null,2)],{type:'application/json'}));a.download='研习室-学习概览.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
</script>
<template>
<div class="study" :class="[route,{'focused':route==='work'&&focusMode}]">
<Finder v-if="finder" :catalog="catalog" :subjects="subjects" @close="finder=false"/>
<div class="bar">
<a href="#home" class="brand" @click="menu=false"><img src="/mark.svg" alt="">研习室</a>
<div v-nav-lens class="links" :class="{expanded:menu}"><a v-for="(title,k) in pages" :key="k" :href="k==='resources'?'#home/resources':'#'+k" @click="menu=false" :aria-current="(route==='home'&&panel!=='papers'?k==='resources':route===k)||(k==='resources'&&route==='book')||(k==='wrong'&&route==='review')||(k==='papers'&&route==='work')?'page':undefined" :class="{current:(route==='home'&&panel!=='papers'?k==='resources':route===k)||(k==='resources'&&route==='book')||(k==='wrong'&&route==='review')||(k==='papers'&&route==='work')}">{{title}}</a></div><i/>
<button class="look" aria-label="查找试卷" @click="finder=true;menu=false"><Search/><span>查找试卷</span><kbd>{{mac?'⌘ K':'Ctrl K'}}</kbd></button>
<a class="github-link" aria-label="GitHub 仓库" title="CHNragdoll / anki-pipeline" href="https://github.com/CHNragdoll/anki-pipeline" target="_blank" rel="noopener"><Github/><span>GitHub</span></a>
<Appearance/><button @click="$emit('theme')" aria-label="切换主题"><Sun v-if="dark"/><Moon v-else/></button>
<button class="phone" :aria-expanded="menu" aria-label="导航菜单" @click="menu=!menu"><X v-if="menu"/><Menu v-else/></button>
</div>
<div class="navback" v-if="menu" @click="menu=false"></div>
<div v-if="busy" class="pending"></div>
<div v-if="error" role="alert">{{error}} <button @click="error=''">关闭</button></div>
<div v-if="route==='loading'" class="empty">正在读取题库…</div>
<NoteReader v-else-if="route==='book'" :key="volume" :volume="volume" :start="start"/>
<div v-else-if="route!=='work'" class="scroll" :key="route+(route==='papers'?'':subject)+panel">
<div class="wrap">
<Front @refresh="refresh().catch(fail)" :panel="panel" v-if="route==='home'" :catalog="catalog" :subjects="subjects" :desk="desk" @fail="fail"/>
<Downloads v-else-if="route==='downloads'"/>
<RecallLibrary v-else-if="route==='wrong'" :subjects="subjects" :done="desk.reviews?.done||0"/>
<Review @saved="refresh" v-else-if="route==='review'" :key="reviewPath" :desk="desk" :subjects="subjects" @memo="memo"/>
<template v-else-if="route==='papers'">
<div class="line archive-title"><h1>真题库</h1><i/><button @click="finder=true"><Search/>查找试卷</button></div><div class="pills lens-tabs" v-nav-lens><a v-for="(title,s) in subjects" :href="'#papers/'+s" :class="{primary:s===subject}">{{title}}</a></div>
<div class="line range"><h2>{{subjectTitle}}</h2><span>{{available.length}} 套</span><i/><button :aria-pressed="onlyDrafts" :class="{soft:onlyDrafts}" @click="onlyDrafts=!onlyDrafts">只看进行中</button><button @click="reverse=!reverse"><ArrowUpDown/>{{reverse?'最早优先':'最新优先'}}</button></div>
<div class="empty" v-if="!available.length">本科目暂无进行中的试卷。<button class="soft" @click="onlyDrafts=false">显示全部年份</button></div>
<section v-else class="paper-shelf" :data-subject="subject" :aria-label="subjectTitle+'历年真题'">
<div class="paper-card" role="group" v-for="(y,index) in available" :key="subject+y" :aria-label="subjectTitle+y+' 年'">
 <button class="paper-cover" :aria-label="'打开'+y+'年'+subjectTitle+'原卷'" @click="year=y;reader()">
  <img :src="'/api/cover/'+subject+'/'+y" :alt="y+' 年'+subjectTitle+'试卷封面'" :loading="index<4?'eager':'lazy'" decoding="async" width="480" height="679">
  <span><BookOpen/>原卷</span>
 </button>
 <div class="paper-meta"><b>{{y}} 年</b><small>{{draft(subject,y)?'已答 '+draft(subject,y)!.answered+' / ':''}}{{catalog[subject][y]}} 题</small></div>
 <progress v-if="draft(subject,y)" :value="draft(subject,y)!.answered" :max="catalog[subject][y]" aria-label="作答进度"/>
 <div class="paper-actions"><button @click="work(subject,y,'one')">逐题</button><button @click="work(subject,y)">{{draft(subject,y)?'继续整卷':'整卷练习'}}</button></div>
</div>
</section>
</template>
<template v-else-if="route==='history'">
<div class="line"><h1>学习记录</h1><i/><button class="soft" @click="download"><Download/>导出概览</button></div>
<h2>进行中</h2><p v-if="!desk.drafts.length">还没有未完成的试卷。</p>
<div class="row" v-for="d in desk.drafts"><b>{{d.yr}} · {{subjects[d.subject]}}</b>已答 {{d.answered}} 题<i/>{{clock(d.seconds)}}<button class="primary" @click="work(d.subject,d.yr)">继续练习</button></div>
<h2>已交卷</h2><p v-if="!desk.reports.length">交卷后可以在这里回看答案。</p>
<div class="row" v-for="r in desk.reports"><b>{{r.yr}} · {{subjects[r.subject]}}</b>{{date(r.edited)}}<i/>答对 {{score(r)}} 题<button class="soft" @click="work(r.subject,r.yr,'report/'+r.id)">回看试卷</button></div>
</template>
<template v-else-if="route==='guide'">
<h1>使用指南</h1>
<div class="box"><h2>间隔复习</h2><p>逐题核对、整卷交卷时的错题和自评待复习的题会自动进入复习队列。先在脑中回忆或作答，按空格显示答案，按 1 至 4 选择重来、困难、良好或简单。FSRS 按评分安排下一次复习，练习记录独立保留。</p><h2>查找试卷</h2><p>按 {{mac?'⌘ K':'Ctrl K'}}，输入科目、年份或两者的组合。用上下键选择，回车打开整卷。在首页选好年份，也可以直接点科目进入该年的试卷。</p><h2>整卷与逐题</h2><p>在真题库选择科目和年份。整卷可连续作答，逐题可立即核对。两种模式共用一份草稿。点击选项再次取消，多选须选全。按字母键选答案，方向键切题。点击原卷旁的专注按钮可收起导航栏，按 Esc 退出专注。</p><h2>交卷与复习</h2><p>交卷后按客观题计算答对数，未答题单列。主观题可对照解析自评，自评只更新个人复习状态。再次练习不会覆盖历史交卷。英语部分题目需配合原卷，部分题目暂无详解。</p><h2>本地数据</h2><p>学习记录保存在本机 PostgreSQL。切换标签页会暂停计时。学习记录可导出概览，完整备份请按安装说明操作。</p></div>
</template>
<template v-else>
<div class="line"><h1>{{pages[route]}} · {{filtered.length}}</h1><i/><select v-model="filter" aria-label="筛选科目"><option value="">全部科目</option><option v-for="(title,s) in subjects" :value="s">{{title}}</option></select></div>

<div v-for="r in filtered" class="row"><div><b>{{subjects[r.subject]}}　{{r.title}}</b><p v-if="r.note" class="written">{{r.note}}</p><button v-if="r.note" class="accent" @click="opened=opened===r.uid?'':r.uid">{{opened===r.uid?'收起':'笔记与作答记录'}}</button><Thread v-if="opened===r.uid" :key="r.uid" :uid="r.uid" @saved="refresh"/></div><i/><button class="soft" @click="work(r.subject,r.year,'one/'+r.uid)">进入练习<ChevronRight/></button></div>
<div v-if="!filtered.length" class="empty"><LibraryBig/><h2>{{filter?'本科目暂无记录':route==='wrong'?'还没有错题':route==='notes'?'还没有笔记':'还没有收藏'}}</h2><p>{{route==='wrong'?'核对答案或交卷后，答错的题会出现在这里。':route==='notes'?'点击题目旁的笔记图标，记下解题思路。':'点击题目旁的星标，把想再看的题留在这里。'}}</p><a href="#papers">去真题库练习 →</a></div>
</template>
</div></div>
<template v-else>
<div class="tools line" :inert="busy">
<a :href="'#papers/'+subject"><ChevronLeft/>{{subjectTitle}}</a>
<select aria-label="年份" v-if="!review" :value="year" @change="work(subject,Number(($event.target as HTMLSelectElement).value),single?'one':'all')"><option v-for="y in years(subject)" :value="y">{{y}} 年</option></select><b v-else>{{year}} 年 · 回看</b>
<div class="switch"><button :class="{active:!single}" @click="single&&toggle()">整卷</button><button :class="{active:single}" @click="!single&&toggle()">逐题</button></div><i/>
<button class="focus-toggle" :aria-label="focusMode?'退出专注':'专注答题'" :title="focusMode?'退出专注':'专注答题'" @click="focusMode=!focusMode"><PanelTopOpen v-if="focusMode"/><PanelTopClose v-else/></button>
<button class="mark-toggle" :aria-pressed="marking" @click="marking=!marking">{{marking?'结束批注':'批注'}}</button>
<button @click="reader"><BookOpen/>原卷</button>
<button v-if="!review" @click="modal='pause'" title="暂停"><Pause/>{{clock(seconds)}}</button>
<button class="phone soft" @click="modal='grid'"><LayoutGrid/>{{done}} / {{items.length}}</button>
<button v-if="!review" class="primary" @click="modal='submit'">交卷</button>
<button v-else class="primary" @click="work(subject,year)">再练一次</button></div>
<div class="workspace" :inert="busy">
<div id="mark-panel" v-show="marking"></div>
<div class="paper-scroll" ref="board" @scroll.passive="scroll">
<div class="paper" :class="{marking}">
<PaperMarks @open="marking=true" :items="items" :active="marking" @locate="(n,translate)=>{if(single)toggle();if(translate)bilingual=true;jump(n,false)}" :key="subject+year" @done="marking=false"/>
<div class="paper-heading">
<h2>{{year}} 年{{subjectTitle}}真题</h2>
<p v-if="review">客观题答对 {{graded}} / {{items.filter(q=>q.options).length}}　·　未作答 {{items.length-done}}　·　用时 {{clock(seconds)}}</p>
<p v-else>共 {{items.length}} 题　·　{{items.filter(q=>q.options).length}} 道客观题　·　{{items.length-items.filter(q=>q.options).length}} 道自评题</p>
</div>
<div v-if="fullPaper" class="full-index">
<label>目录 <select aria-label="整卷目录" @change="locate"><option value="" disabled selected>选择章节或题目</option>
<template v-for="{q,n} in visible" :key="q.id">
<template v-for="(part,j) in q.full?.before" :key="j"><option v-if="part.title" :value="'chapter-'+n+'-'+j">{{part.title}}</option></template>
<option :value="'item-'+n">　　第 {{q.full?.number}} 题</option></template></select></label>
<button :aria-pressed="bilingual" @click="bilingual=!bilingual">{{bilingual?'隐藏':'显示'}}中文译文</button>
<button :aria-pressed="focusMode" @click="focusMode=!focusMode">{{focusMode?'退出沉浸':'沉浸模式'}}</button>
</div>
<div :class="{'english-sheet':fullPaper}">
<template v-for="{q,n} in visible" :key="q.id+'-'+reportId">
<EnglishSection v-if="fullPaper&&q.full?.before.length&&!q.full.writing" :section="q.full" :n="n" :bilingual="bilingual" :id="'section-'+n">
<Stopwatch v-if="segments[n]" class="part-watch" :label="segments[n]!.label" :seconds="elapsed['part-'+q.id]" :running="activePart==='part-'+q.id" :readonly="review" @toggle="toggleTime('part-'+q.id)"/>
</EnglishSection>
<Question @saved="refresh" :printed="fullPaper" :bilingual="fullPaper&&bilingual" :q="q" :n="n" :value="choices[q.id]||''" :flag="flags.includes(q.id)" :star="!!records[q.id]?.star" :note="records[q.id]?.note||''" :review="review" :single="single" :result="results[q.id]" @select="v=>select(q,v,n)" @grade="v=>grade(q,v)" @mark="flag(q)" @memo="(s,t)=>memo(q,s,t)" @zoom="side=>{zoom={q,side};z=100;modal='zoom'}">
<template #writingTime v-if="fullPaper&&q.full?.writing">
<Stopwatch v-if="segments[n]" class="part-watch" :label="segments[n]!.label" :seconds="elapsed['part-'+q.id]" :running="activePart==='part-'+q.id" :readonly="review" @toggle="toggleTime('part-'+q.id)"/>
</template>
<template #timing><Stopwatch :label="'第 '+(q.full?.number??n+1)+' 题'" :seconds="elapsed[q.id]" :running="activeQ===q.id" :readonly="review" @toggle="toggleTime(q.id)"/></template>
</Question>
</template></div>
<div v-if="!single&&!review" class="line"><i/><button class="primary" @click="modal='submit'">检查并交卷 <ArrowRight/></button></div>
</div></div>
<div v-show="!marking" class="rail" :class="{popup:modal==='grid'}">
<div class="line"><b>答题卡</b><i/><span>{{done}} / {{items.length}}</span><button class="phone" aria-label="关闭答题卡" @click="modal=''"><X/></button></div>
<progress :value="done" :max="items.length"/>
<div class="legend"><span>{{review?'答对':'已答'}} {{review?graded:done}}</span><span>未答 {{items.length-done}}</span><button @click="jump(items.findIndex(q=>flags.includes(q.id)))"><Flag/>{{flags.length}}</button></div>
<div class="matrix"><button v-for="(q,n) in items" :key="q.id" :title="q.title" :class="{focus:n===pos,answered:!!choices[q.id],right:results[q.id]?.correct,mistake:results[q.id]?.correct===false,tagged:flags.includes(q.id)}" @click="jump(n)">{{q.full?.number??n+1}}<small v-if="q.id in elapsed">{{clock(elapsed[q.id]).replace(/^00:/,'')}}</small></button></div>
<div v-if="timed.length" class="timed-list" aria-label="分项用时">
<div v-for="row in timed" :key="row.id"><button @click="locateTime(row)">{{row.label}}</button>
<Stopwatch :label="row.label" :seconds="elapsed[row.id]" :running="activePart===row.id||activeQ===row.id" :readonly="review" @toggle="toggleTime(row.id)"/></div>
</div>
<button class="soft" v-if="done<items.length" @click="jump(items.findIndex(q=>!choices[q.id]))">定位未答题 <ChevronRight/></button>
<p v-if="!review">{{saving||'作答后自动保存'}}</p>
</div></div>
<div class="line pager" v-if="single"><button :disabled="pos===0" @click="jump(pos-1)"><ChevronLeft/>上一题</button><span>{{pos+1}} / {{items.length}}</span><button v-if="pos+1<items.length||review" class="primary" :disabled="pos+1===items.length" @click="jump(pos+1)">下一题<ChevronRight/></button><button v-else class="primary" @click="modal='submit'">检查并交卷</button></div>
<div v-if="modal" class="shade" @click.self="modal=''">
<div v-if="modal!=='grid'" class="dialog" :class="{large:modal==='zoom'}">
<div class="line"><b>{{modal==='submit'?'交卷确认':modal==='pause'?'已暂停计时':'放大查看'}}</b><i/><button aria-label="关闭" @click="modal=''"><X/></button></div>
<template v-if="modal==='submit'"><h2>已完成 {{done}} / {{items.length}} 题</h2>
<p>还有 {{items.length-done}} 题未答，{{flags.length}} 题标记存疑。交卷后保留本次记录，主观题自行核对。</p>
<div class="line"><button class="soft" v-if="done<items.length" @click="jump(items.findIndex(q=>!choices[q.id]))">检查未答题</button><i/><button class="primary" :disabled="busy" @click="submit">确认交卷</button></div></template>
<template v-if="modal==='pause'"><h1>{{clock(seconds)}}</h1><button class="primary" @click="modal=''"><Play/>继续作答</button></template>
<template v-if="modal==='zoom'&&zoom"><div class="line"><ZoomControl v-model="z" :min="50" :max="300" :step="25" label="题面"/></div><div class="pan"><div :style="{width:z+'%'}"><img v-if="zoom.side==='f'" style="width:100%;background:white" :src="'/api/item/'+zoom.q.id+'/f?v=9'" alt="原卷配图"/><Plate v-else :uid="zoom.q.id" :side="zoom.side" :size="zoom.q.sizes[zoom.side]"/></div></div></template>
</div></div>
</template>
</div>
</template>
<style src="./study.css"></style>

<style src="./themes.css"></style>
<style src="./shelf.css"></style>
