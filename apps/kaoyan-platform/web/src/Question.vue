<script setup lang="ts">
import {ref,computed} from 'vue'
import {Flag,Star,NotebookPen,ChevronDown,Check,ZoomIn} from 'lucide-vue-next'
import Thread from './Thread.vue'
import Plate from './Plate.vue'
import {api,type Q,type Result} from './study'
const p=defineProps<{q:Q,printed?:boolean,bilingual?:boolean,n:number,value:string,flag:boolean,star:boolean,note:string,result?:Result,review:boolean,single:boolean,recall?:boolean,flipped?:boolean}>()
const emit=defineEmits<{saved:[],select:[v:string],mark:[],memo:[star:boolean,text:string],grade:[v:string],zoom:[side:string]}>()
const translationTask=computed(()=>!!p.q.full&&!p.q.options&&!p.q.full.writing&&p.q.answer)
const writing=computed(()=>p.q.full?.writing)
const reveal=ref(false), editing=ref(false)
const full=computed(()=>p.printed?p.q.full:undefined)
const compactRow=computed(()=>full.value&&full.value.kind!=='normal')
const open=computed(()=>p.recall?p.flipped:reveal.value)
const preview=ref(''),loading=ref(false),failed=ref(false)
const key=computed(()=>p.result?.key||(open.value?preview.value:''))
async function loadKey(){
 if(!p.q.options||p.result||preview.value||loading.value)return
 loading.value=true
 failed.value=false
 try{preview.value=(await api('item/'+p.q.id+'/answer/key')).key}
 catch{failed.value=true}
 finally{loading.value=false}
}
function toggle(){
 reveal.value=!open.value
 if(reveal.value)loadKey()
}
function status(k:string){
 if(!key.value)return ''
 if(key.value.includes(k))return p.value.includes(k)?'选对':p.value?'漏选':'正确答案'
 return p.value.includes(k)?'选错':''
}
const translated=computed(()=>{
 const t=p.bilingual?p.q.full?.translation:undefined
 if(!t)return
 const starts=t.lines.flatMap((l,i)=>l[2]===2?[i]:[])
 const groups=starts.map((a,i)=>{
  const lines=t.lines.slice(a,starts[i+1])
  return {uid:t.id,size:t.size,lines,top:lines[0][0]/t.size[1],end:lines[lines.length-1][1]/t.size[1]}
 })
 const count=groups.length-p.q.options.length
 return {stem:groups.slice(0,count),options:groups.slice(count)}
})
function pick(k:string){
 if(p.review||p.result)return
 emit('select',p.value.includes(k)?p.value.replace(k,''):p.q.multi?p.value+k:k)
}
</script>
<template>
<div class="question" :class="full?.kind" :id="'item-'+n">
<div v-if="full&&q.figure&&q.options&&full.before.length" class="box order-diagram">
<button class="paperFigure" aria-label="放大排序图" @click="emit('zoom','f')"><img :src="'/api/item/'+q.id+'/f?v=9'" loading="lazy" alt="排序题共用图"/></button>
</div>
<div class="qtop"><b v-if="full">第 {{full.number}} 题</b><b v-else>{{String(n+1).padStart(2,'0')}}</b><span v-if="!full">{{q.title.replace(/^\d{4}\s*年?\s*·\s*/,'')}}</span>
<slot name="timing"/><i/><button v-if="full&&q.answer&&!recall" class="show-answer" @click="toggle">{{translationTask?(open?'收起译文':'查看参考译文'):(open?'收起解析':'查看答案')}}</button>
<button title="标记存疑" aria-label="标记存疑" v-if="!review&&!recall" :class="{marked:flag}" @click="emit('mark')"><Flag :fill="flag?'currentColor':'none'"/></button>
<button aria-label="收藏题目" title="收藏题目" :class="{marked:star}" @click="emit('memo',!star,note)"><Star :fill="star?'currentColor':'none'"/></button>
<button title="笔记与作答记录" aria-label="笔记" :class="{accent:note}" @click="editing=!editing"><NotebookPen/></button>
<button title="放大题面" aria-label="放大题面" @click="emit('zoom','q')"><ZoomIn/></button></div>
<div class="box">
<details v-if="q.material&&!full&&!writing" :open="single"><summary>阅读材料</summary><Plate :uid="q.id" side="m" :size="q.sizes.m" :lines="q.lines.m" @dblclick="emit('zoom','m')"/><button @click="emit('zoom','m')">放大材料</button></details>
<div v-if="writing" class="writing-prompt" :id="'section-'+n">
<div class="writing-head"><div><h3 v-for="(part,j) in q.full?.before" :key="j" :id="'chapter-'+n+'-'+j">{{part.title}}</h3></div><slot name="writingTime"/></div>
<div class="writing-directions">
<strong>Directions:</strong>
<div v-for="block in writing" :key="block.id" :class="{email:block.email}">
<Plate :uid="block.id" :size="block.size" :lines="block.lines" side="p" :font-size="16"/>
</div></div></div>
<Plate v-else-if="!compactRow" :font-size="full?16:undefined" :uid="q.id" side="q" :size="q.sizes.q" :lines="q.lines.q" :end="q.cuts?.[0]"/>
<Plate v-for="(line,i) in translated?.stem" :key="i" class="translation" v-bind="line" side="p" :font-size="15"/>
<button v-if="q.figure&&(!full||!q.options)" class="paperFigure" aria-label="放大原卷配图" @click="emit('zoom','f')"><img :src="'/api/item/'+q.id+'/f?v=9'" loading="lazy" alt="原卷配图"/></button>
<div v-if="q.options" class="choices" :class="{compact:!q.cuts}">
<button v-for="(k,j) in q.options" :key="k" :aria-label="'选项 '+k+' '+status(k)" :aria-pressed="value.includes(k)" :disabled="review||!!result" :class="{picked:value.includes(k),right:key.includes(k)&&status(k)!=='漏选',mistake:status(k)==='选错',missed:status(k)==='漏选'}" @click="pick(k)">
<span class="radio-dot" :class="{square:q.multi}" aria-hidden="true"><Check v-if="q.multi&&value.includes(k)" :size="13" :stroke-width="3"/></span><span class="choice-content"><Plate v-if="q.cuts&&full?.kind!=='order'" :font-size="full?15:undefined" :uid="q.id" side="q" :size="q.sizes.q" :lines="q.lines.q" :top="q.cuts[j]" :end="q.cuts[j+1]"/><b v-else>{{k}}</b><Plate v-if="translated?.options[j]" v-bind="translated.options[j]" side="p" class="translation" :font-size="14"/></span></button></div>
<textarea v-else-if="!review" :readonly="flipped" aria-label="作答内容" placeholder="写下解题思路或答案，也可以在纸上作答" maxlength="6000" :value="value" @input="emit('select',($event.target as HTMLTextAreaElement).value)"/>
<p v-else class="written">{{value||'未作答'}}</p>
<div v-if="!full||result||key" class="qbottom">
<div v-if="q.options&&key" class="preview" role="status">
<span>我的答案 <b :class="!value?'':value.split('').sort().join('')===key?'correct':'incorrect'">{{value||'未作答'}}</b></span>
<span>正确答案 <b class="correct">{{key}}</b></span>
</div>
<span v-else-if="result" :class="result.correct===false?'red':'accent'">{{result.correct===null?(recall?'请自评':value?'待自评':'未作答'):result.correct?'回答正确':'回答错误'}} {{!recall&&result.correct===false?' · 已加入复习':''}}</span>
<span v-else>{{q.options?(q.multi?'多选题':'单选题'):'主观题 · 自评'}} {{value&&q.options?' · 已选 '+value:''}}</span><i/>
<button v-if="!recall&&single&&!result&&!review&&q.options" class="primary" :disabled="!value" @click="reveal=true;emit('grade',value)">核对答案</button>
<button v-if="!full&&!recall&&q.answer" class="soft" @click="toggle">{{translationTask?(open?'收起译文':'查看参考译文'):(open?'收起解析':'查看答案')}}<ChevronDown :style="{transform:open?'rotate(180deg)':''}"/></button></div>
<div v-if="open&&q.answer" class="answer">
<template v-if="q.options&&!result&&!key">
<button v-if="failed" @click="loadKey">答案读取失败，重试</button>
<span v-else>正在读取答案…</span>
</template>
<button @click="emit('zoom','a')">{{translationTask?'参考译文':'参考答案与解析'}} <ZoomIn/></button><Plate v-if="!(full&&key&&q.sizes.a[1]<=50&&q.lines.a?.length===1)" :uid="q.id" side="a" :size="q.sizes.a" :lines="q.lines.a"/></div>
<div class="line" v-if="!recall&&!q.options&&(open||!q.answer||review)"><span v-if="!q.answer">暂无参考答案</span><i/><button @click="emit('grade','no')">待复习</button><button class="soft" @click="emit('grade','yes')">已掌握</button></div>
<div v-if="editing"><strong>笔记与作答记录</strong><Thread :key="q.id" :uid="q.id" :answer="value" :revision="result" @saved="emit('saved')"/></div>
<p v-else-if="note&&(!recall||flipped)" class="written">笔记 · {{note}}</p>
</div></div>
</template>

<style scoped>
.writing-prompt .writing-head{display:flex;justify-content:space-between;align-items:center;gap:8px}
.writing-prompt h3{font-size:17px;margin:0 0 8px}
.writing-directions{line-height:1.8;background:color-mix(in srgb,var(--wash) 64%,transparent);border-left:3px solid #bfd1e0;padding:14px 19px;margin:8px 0 17px}
.writing-directions .email{margin:14px 0;background:var(--paper);border:1px solid var(--edge);padding:14px;border-radius:8px}

.box button.paperFigure{display:block;width:min(100%,665px);height:auto;margin:14px auto;padding:8px;background:white;cursor:zoom-in;box-sizing:border-box}
.paperFigure img{display:block;width:100%;height:auto;max-height:460px;object-fit:contain}
.study .question .box.order-diagram{margin-top:20px;padding:14px}
.order-diagram button.paperFigure{margin:auto}
.choice-content{display:block;min-width:0;flex:1;text-align:left}.translation{margin-top:5px}.preview{display:flex;gap:16px;align-items:center;flex-wrap:wrap;line-height:1.65;font-size:14px;row-gap:2px}
.preview span{white-space:nowrap}
.preview b{margin-left:5px;font-size:16px}
.preview .correct{color:var(--ok)}
.preview .incorrect{color:var(--bad)}
.study .question .qbottom{flex-wrap:wrap}
.study .choices button{transition:none;gap:8px;min-width:0;justify-content:flex-start;text-align:left}
.study .choices button.picked:not(:is(.mistake,.right,.missed)){background:#e4edff;border-color:#386ec2;color:#285da9;box-shadow:inset 3px 0 #386ec2}
.dark .study .choices button.picked:not(:is(.mistake,.right,.missed)){background:#263f64;color:#c2daff}
.study .choices button .radio-dot{display:inline-grid;place-items:center;flex:none;box-sizing:border-box;width:16px;height:16px;border:1.5px solid var(--muted);border-radius:50%}
.study .choices button .radio-dot.square{border-radius:4px}
.study .choices button.picked .radio-dot{border-color:currentColor}
.study .choices button.picked .radio-dot:not(.square)::after{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
.study .choices button.picked .square{background:currentColor}
.study .choices button.picked .square svg{color:var(--paper);width:13px;height:13px}
.study .choices button:is(.mistake,.right,.missed){
 background:var(--result-bg)!important;color:var(--result-text)!important;
 border-color:var(--result-edge)!important;box-shadow:inset 3px 0 var(--result-edge)!important;

}
.study .choices button.right{--result-bg:#edf9f1;--result-edge:#2a8b52;--result-text:#1b6240}
.study .choices button.mistake{--result-bg:#fff0f0;--result-edge:#d34b58;--result-text:#a12635}
.study .choices button.missed{--result-bg:#fffae9;--result-edge:#c49a2d;--result-text:#876314;border-style:dashed}
.dark .study .choices button.right{--result-bg:#193d30;--result-text:#bbefd0}
.dark .study .choices button.mistake{--result-bg:#4b2631;--result-text:#ffcad0}
.dark .study .choices button.missed{--result-bg:#45391c;--result-text:#f6dfa2}
.study .choices button:is(.mistake,.right,.missed) .plate{flex:1;min-width:0}
.study .choices button:is(.mistake,.right,.missed) .radio-dot{border-color:currentColor}
</style>
