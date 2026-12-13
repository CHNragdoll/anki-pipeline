<script setup lang="ts">
import {computed} from 'vue'
import Plate from './Plate.vue'
import type {FullSection} from './study'
const props=defineProps<{section:FullSection,n:number,bilingual:boolean}>()
type Passage=NonNullable<FullSection['before'][number]['src']>
// Number of translations following each English paragraph in 8765's full-paper DOM.
// Only non-1:1 passages need an override. Asset IDs are hashes of the source markup.
const counts:Record<string,number[]>={
  'e38c8d9a5aa2b7f23372c4fd': [1, 0, 1, 1], // 2002-01
  'de778088e371946b31f883ce': [0, 1, 1, 0, 1, 0, 1, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1], // 2005-01
  '671aafcbfc1f88fb9dff8f1a': [1, 1, 1, 1, 1, 2], // 2005-01
  '151c155f64d8250a13961001': [1, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1], // 2006-01
  '43187b1d2b5831e3c8dd02e6': [1, 1, 2, 1, 1], // 2006-01
  '4db4d08d794e957b5db9265a': [1, 1, 0, 1], // 2007-01
  '77e6f522f68f657f2fc2013c': [1, 1, 1, 1, 1, 1, 2], // 2008-01
  'cdc893088c2e28d29c0dd60e': [1, 1, 1, 1, 1, 1, 2], // 2013-01
  '1788c43034d1a96e4b176302': [1, 1, 0, 1, 1], // 2014-01
  '1db8702c0e0a8c724fec1747': [1, 1, 1, 1, 1, 2], // 2020-01
  'cba47cac23afe22563b99611': [0, 1, 1, 1, 1, 1], // 2024-01
  'a7e0286ded347db86bd19efc': [1, 1, 1, 2], // 2012-02
  'dc9ca3ad064f28b630ae0836': [1, 1, 1, 0, 1, 1, 1, 1], // 2015-02
  'e36e2bca472aad1cd9f2c717': [1, 1, 1, 1, 1, 1, 2], // 2023-02
}
function paragraphs(p:Passage){
 const starts=p.lines.flatMap((line,i)=>!i||line[2]===2?[i]:[])
 return starts.map((start,i)=>{
  const end=starts[i+1]??p.lines.length
  return {lines:p.lines.slice(start,end),top:p.lines[start][0]/p.size[1],end:p.lines[end-1][1]/p.size[1]}
 })
}
const parts=computed(()=>props.section.before.map(part=>{
 const {src,zh}=part
 if(!props.bilingual||!src||!zh)return {...part,pairs:null}
 const en=paragraphs(src),cn=paragraphs(zh)
 const map=counts[src.id]??en.map(()=>1)
 if(!en.length||map.length!==en.length||map.reduce((a,b)=>a+b,0)!==cn.length)return {...part,pairs:null}
 let i=0
 return {...part,pairs:en.map((line,index)=>{
  const start=i
  i+=map[index]
  return {line,translations:cn.slice(start,i)}
 })}
}))
</script>
<template>
<section class="box english-material"><slot/>
<template v-for="(part,j) in parts" :key="j">
<h3 v-if="part.title" :id="'chapter-'+n+'-'+j" :class="{minor:!part.title.startsWith('Section')}">{{part.title}}</h3>
<div v-else-if="part.src" :class="part.direction?'instructions':'passage'">
<strong v-if="part.direction">Directions:</strong>
<template v-if="part.pairs&&part.zh">
<div v-for="(pair,i) in part.pairs" :key="i" class="paragraph-pair">
<Plate :uid="part.src.id" side="p" :size="part.src.size" v-bind="pair.line" :font-size="16"/>
<div v-for="(line,k) in pair.translations" :key="k" class="parallel">
<Plate :uid="part.zh.id" side="p" :size="part.zh.size" v-bind="line" :font-size="15"/>
</div>
</div>
</template>
<template v-else>
<Plate :uid="part.src.id" side="p" :size="part.src.size" :lines="part.src.lines" :font-size="16"/>
<div v-if="bilingual&&part.zh" class="parallel"><Plate :uid="part.zh.id" side="p" :size="part.zh.size" :lines="part.zh.lines" :font-size="15"/></div>
</template>
</div>
</template>
</section>
</template>
<style>
.study.work .full-index{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:16px 0}
.study.work .full-index label{display:flex;flex:1 1 220px;align-items:center;gap:10px;font-weight:600}
.study.work .full-index :is(select,button){padding:0 12px;height:40px;border-radius:6px;background:var(--paper);border:1px solid var(--edge);font-size:14px}
.study.work .full-index select{min-width:0;width:0;flex:1;color:inherit}
.study.work .full-index button:is(:hover,[aria-pressed=true]){color:var(--focus);background:var(--pale)}
.study:is(.work,.review) .english-sheet{container-type:inline-size;margin-bottom:20px}
.english-sheet .english-material:not(:first-child){margin-top:28px}
.english-sheet .english-material>:first-child{margin-top:0}
.english-sheet .english-material>:last-child{margin-bottom:0}
[data-skin=glass] .study .english-material{border-radius:20px}
.english-sheet h3{font-size:19px;line-height:1.5;margin:28px 0 12px;scroll-margin-top:15px}
.english-sheet h3:first-child{margin-top:0}
.english-sheet h3.minor{font-size:17px}
.english-sheet .instructions{line-height:1.8;background:color-mix(in srgb,var(--wash) 64%,transparent);border-left:3px solid #bfd1e0;padding:14px 19px;margin:10px 0 17px}
.english-sheet .passage{margin:16px 0 24px}
.english-sheet .paragraph-pair + .paragraph-pair{margin-top:18px}
.english-sheet .parallel{margin-top:5px;padding-left:12px;border-left:2px solid var(--edge)}
.english-sheet .question:is(.cloze,.order) .box{padding:clamp(10px,1.4vw,18px)}
.study:is(.work,.review) .english-sheet .qtop b{font-size:16px;white-space:nowrap}
.study:is(.work,.review) .english-sheet .qtop .show-answer{border:1px solid var(--edge);border-radius:5px;background:var(--wash);font-size:12px;min-height:30px;width:auto;padding:4px 9px}
.study:is(.work,.review) .english-sheet .choices{margin:8px 0 0;gap:8px}
.study:is(.work,.review) .english-sheet :is(.cloze,.order) .choices:first-child{margin-top:0}
.study:is(.work,.review) .english-sheet .cloze .choices{grid-template-columns:repeat(4,minmax(0,1fr))}
.study:is(.work,.review) .english-sheet .order .choices{grid-template-columns:repeat(auto-fit,minmax(56px,1fr))}
.study:is(.work,.review) .english-sheet .choices button{padding:7px 9px;gap:8px;min-width:0;border-radius:6px;min-height:42px;justify-content:flex-start}
.study:is(.work,.review) .english-sheet .choices button:not(.picked,.right,.mistake,:hover){background:transparent}

@container (max-width:690px){.study:is(.work,.review) .english-sheet .cloze .choices{grid-template-columns:repeat(2,minmax(0,1fr))}}
@container (max-width:360px){.study:is(.work,.review) .english-sheet .qtop button:not(.show-answer){min-width:26px;width:26px;padding:3px}.study:is(.work,.review) .english-sheet .choices button{gap:4px;padding:5px}.english-sheet .instructions{padding:10px}}
@media(max-width:600px){
 .study.work .full-index label{flex-basis:100%}
 .study.work .full-index button{flex:1}
}
</style>
