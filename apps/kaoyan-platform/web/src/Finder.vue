<script setup lang="ts">
import {computed,ref,onMounted,nextTick} from 'vue'
import {Search,X,ArrowUpRight} from 'lucide-vue-next'
const p=defineProps<{subjects:Record<string,string>,catalog:Record<string,Record<number,number>>}>()
const emit=defineEmits<{close:[]}>()
const dialog=ref<HTMLDialogElement>(),input=ref<HTMLInputElement>(),term=ref(''),active=ref(0)
const rows=computed(()=>{
 const query=term.value.replace(/年|考研|\s+/g,'')
 const yr=query.match(/(?:19|20)\d{2}/)?.[0]||''
 const subject=query.replace(yr,'').replace(/(英语|数学)([123])/g,(_,s,n)=>s+' 一二三'[n])
 return Object.entries(p.subjects).flatMap(([s,name])=>Object.entries(p.catalog[s]||{}).map(([year,n])=>({name,s,year,n})))
 .filter(({name,year})=>(!yr||year===yr)&&(name.replaceAll(' ','').includes(subject)||year.includes(subject))).sort((a,b)=>+b.year- +a.year)
})
function move(d:number){
 if(!rows.value.length)return
 active.value=(active.value+d+rows.value.length)%rows.value.length
 nextTick(()=>dialog.value?.querySelector('.highlight')?.scrollIntoView({block:'nearest'}))
}
function choose(){
 const r=rows.value[active.value]
 if(r){location.hash='work/'+r.s+'/'+r.year+'/all';dialog.value?.close()}
}
onMounted(()=>{dialog.value?.showModal();input.value?.focus()})
</script>
<template>
<dialog class="finder" ref="dialog" aria-label="查找试卷" @close="emit('close')" @click.self="dialog?.close()" @keydown.up.prevent="move(-1)" @keydown.down.prevent="move(1)">
<div class="line"><Search/><input ref="input" type="search" placeholder="输入科目或年份，如 2026 数学一" aria-label="科目或年份" v-model="term" @input="active=0" @keydown.enter="!$event.isComposing&&choose()"><button v-if="term" aria-label="清空搜索" @click="term='';input?.focus()"><X/></button><button v-else aria-label="关闭搜索" @click="dialog?.close()"><X/></button></div>
<div class="matches"><p v-if="!rows.length">没有匹配的试卷，请换一个科目或年份。</p>
<button v-for="(r,j) in rows" :key="r.s+r.year" :class="{highlight:active===j}" @click="active=j;choose()" @focus="active=j"><b>{{r.name}}</b>{{r.year}} 年<i/>{{r.n}} 题 <ArrowUpRight/></button></div>
<div class="line">{{rows.length}} 套试卷<i/>↑ ↓ 选择　回车打开整卷</div>
</dialog>
</template>
