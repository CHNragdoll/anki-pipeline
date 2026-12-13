<script lang="ts">
// Keep unsent comments in memory when a virtual page or card is unmounted.
const drafts=new Map<string,{body:string,photo:string,reply?:number}>()
</script>
<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount,watch} from 'vue'
import {ImagePlus,Send,X} from 'lucide-vue-next'
import {api,clock} from './study'
import {stamp} from './timeline'
const props=defineProps<{uid:string,answer?:string,revision?:unknown,parts?:{owner:string,anchor:string}[]}>()
const emit=defineEmits<{saved:[]}>()
type EventRow={id?:number,kind:string,created:string,reply?:number,body?:string,answer?:string,photo?:boolean,due?:string,rating?:number,seconds?:number}
const rows=ref<EventRow[]>([]),body=ref(''),photo=ref(''),reply=ref<EventRow>(),error=ref(''),busy=ref(false)
const input=ref<HTMLInputElement>(),editor=ref<HTMLTextAreaElement>(),lightbox=ref<HTMLDialogElement>(),picture=ref('')
let token=crypto.randomUUID(),version=0
async function load(){
 const request=++version
 try{const items=await api('threads/'+props.uid);if(request===version)rows.value=items}catch{error.value='记录读取失败，请重试'}
}
onMounted(async()=>{
 const draft=drafts.get(props.uid)
 if(draft){body.value=draft.body;photo.value=draft.photo}
 await load()
 if(draft?.reply)reply.value=rows.value.find(x=>x.id===draft.reply)
})
onBeforeUnmount(()=>{
 if(body.value||photo.value)drafts.set(props.uid,{body:body.value,photo:photo.value,reply:reply.value?.id})
 else drafts.delete(props.uid)
})
watch(()=>props.revision,load)
async function attach(file?:File){
 if(!file||busy.value)return
 error.value='';busy.value=true
 const url=URL.createObjectURL(file)
 try{
  if(!file.type.startsWith('image/')||file.size>25*1024*1024)throw Error()
  const img=new Image();img.src=url;await img.decode()
  const k=Math.min(1,2400/Math.max(img.naturalWidth,img.naturalHeight))
  const canvas=document.createElement('canvas')
  canvas.width=Math.max(1,Math.round(img.naturalWidth*k));canvas.height=Math.max(1,Math.round(img.naturalHeight*k))
  const ctx=canvas.getContext('2d')!
  ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height)
  const jpeg=canvas.toDataURL('image/jpeg',.88).split(',')[1]
  if(!jpeg||jpeg.length>4200000)throw Error()
  photo.value=jpeg
 }catch{error.value='无法加载照片，请换一张较小的 JPG 或 PNG 图片'}
 finally{URL.revokeObjectURL(url);busy.value=false;if(input.value)input.value.value=''}
}
async function save(){
 if(busy.value||(!body.value.trim()&&!photo.value))return
 busy.value=true;error.value=''
 try{
  await api('threads/'+props.uid,{token,parts:props.parts,body:body.value,photo:photo.value,answer:props.answer,reply:reply.value?.id},'POST')
  drafts.delete(props.uid);body.value='';photo.value='';reply.value=undefined;token=crypto.randomUUID()
  emit('saved');await load()
 }catch{error.value='发送失败，内容已保留，请重试'}
 finally{busy.value=false}
}
</script>
<template>
<section class="journal" @keydown.stop>
<div v-if="reply" class="quote">回复 · {{reply.body||'照片'}} <button @click="reply=undefined">取消</button></div>
<textarea ref="editor" v-model="body" maxlength="4000" :disabled="busy" placeholder="写下想法，或粘贴手写照片…" @paste="attach($event.clipboardData?.files[0])" @keydown.meta.enter.prevent="save" @keydown.ctrl.enter.prevent="save"/>
<div v-if="photo"><img class="thumb" :src="'data:image/jpeg;base64,'+photo" alt="待发送"><button aria-label="移除照片" @click="photo=''"><X/></button></div>
<div class="actions"><input hidden ref="input" type="file" accept="image/*" @change="attach(input?.files?.[0])">
<button @click="input?.click()" :disabled="busy"><ImagePlus/> 照片</button>
<button class="primary" :disabled="busy||(!body.trim()&&!photo)" @click="save"><Send/>{{reply?'回复':'添加笔记'}}</button></div>
<p v-if="error" role="alert">{{error}}</p>
<div v-for="e in rows" :key="e.created+e.kind" class="event">
<div class="meta"><b>{{e.kind}}</b><time>{{stamp(e.created)}}</time></div>
<div v-if="e.reply" class="quote">{{rows.find(x=>x.id===e.reply)?.body||'手写照片'}}</div>
<p v-if="e.body">{{e.body}}</p>
<p v-if="e.rating">{{['','重来','困难','良好','简单'][e.rating]}} · 下次 {{stamp(e.due!)}}</p>
<p v-if="e.answer||e.seconds!=null" class="response">我的答案　{{e.answer||'未作答'}}</p>
<p v-if="e.seconds!=null">用时 {{clock(e.seconds)}}</p>
<button v-if="e.photo" @click="picture='/api/photos/'+e.id;lightbox?.showModal()"><img class="thumb" loading="lazy" :src="'/api/photos/'+e.id" alt="放大手写照片"></button>
<button class="reply" v-if="e.id" @click="reply=e;editor?.focus()">回复</button>
</div>
<dialog ref="lightbox" @click="lightbox?.close()"><button aria-label="关闭大图"><X/></button><img v-if="picture" :src="picture" alt="手写照片"></dialog>
</section>
</template>
<style scoped>
.journal{font-size:14px;text-align:left;margin:14px 0;min-width:0;overflow-wrap:anywhere;color:var(--ink)}
.journal textarea{box-sizing:border-box;width:100%;min-height:84px;height:84px;resize:vertical;padding:12px;border-radius:14px;background:var(--paper);border:1px solid var(--edge);color:inherit;font:inherit}
.journal .actions,.journal .meta{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
.journal button{display:inline-flex;align-items:center;gap:5px;font-size:13px;min-height:32px}
.journal input[hidden]{display:none}.journal .primary{padding:6px 14px;border-radius:20px}.journal svg{width:16px}
.event{border-left:1px solid var(--edge);padding:0 0 14px 16px;position:relative}.event:first-of-type{margin-top:14px}
.actions{margin:6px 0 22px}.event:before{content:'';position:absolute;left:-4px;top:6px;width:7px;height:7px;border-radius:50%;background:var(--focus)}
.journal p{white-space:pre-wrap;margin:5px 0;line-height:1.65}.journal time,.response,.quote{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.quote{border-left:2px solid var(--focus);padding:4px 8px;max-height:74px;overflow:auto}.reply{color:var(--focus)}
.journal img.thumb{width:auto;max-width:100%;max-height:140px;border-radius:9px;display:block;margin:8px 0}
dialog{margin:auto;background:var(--paper);color:inherit;border:0;padding:12px;border-radius:16px}dialog::backdrop{background:#08112599}dialog img{display:block;max-width:86vw;max-height:80vh}
</style>
