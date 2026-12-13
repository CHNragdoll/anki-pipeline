import {installGlassScene} from "./glassScene"
// Generate a normal map for a pill. The middle stays flat and the rim bends the backdrop.
export function installLens(){
 installGlassScene()
 const ns='http://www.w3.org/2000/svg'
 const defs=document.createElementNS(ns,'svg')
 defs.style.cssText='position:absolute;width:0;height:0;pointer-events:none'
 document.body.append(defs)
 function lens(id:string,w:number,h:number){
 const radius=h/2
 const canvas=document.createElement('canvas')
 canvas.width=w;canvas.height=h
 const ctx=canvas.getContext('2d')
 if(!ctx)return
 const pixels=ctx.createImageData(w,h)
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  const dx=x-Math.max(radius,Math.min(w-radius,x)),dy=y-radius
  const r=Math.hypot(dx,dy),f=Math.max(0,(r-radius+9)/9)**2
  pixels.data.set([128-126*dx/radius*f,128-126*dy/radius*f,128,255],4*(y*w+x))
 }
 ctx.putImageData(pixels,0,0)
 const filter=document.createElementNS(ns,'filter')
 filter.id=id
 filter.setAttribute('color-interpolation-filters','sRGB')
 filter.setAttribute('x','0%');filter.setAttribute('y','0%')
 filter.setAttribute('width','100%');filter.setAttribute('height','100%')
 filter.innerHTML='<feImage href="'+canvas.toDataURL()+'" width="100%" height="100%" preserveAspectRatio="none" result="rim"/><feDisplacementMap in="SourceGraphic" in2="rim" scale="20" xChannelSelector="R" yChannelSelector="G"/>'
 defs.append(filter)
 }
 lens('lens',144,48)
 lens('nav-glass',1200,60)
 lens('compact-glass',375,52)
 lens('reader-glass',430,48)
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 const selector='.startline a,.study .primary,.study .look,.ratings button,.study .review-cta,.study .qtop button,.study .zoom-control button,.study .tools button,.study .matrix button,.study .qbottom button,.study .pager button,.study .downloads-list a,.study .dl-title label'
 function spring(e:PointerEvent){
  if(document.documentElement.dataset.skin!=='glass'||reduced.matches)return
  const el=(e.target as Element).closest<HTMLElement>(selector)
  if(!el||el.matches(':disabled')||el.contains(e.relatedTarget as Node))return
  const press=e.type==='pointerdown'
  if(!press&&(e.pointerType!=='mouse'||el.closest('.matrix,.tools,.qtop,.zoom-control')))return
  const frames=Array.from({length:43},(_,i)=>{
   const t=i/60
   function move(omega:number,zeta:number){return Math.exp(-omega*zeta*t)*Math.sin(omega*Math.sqrt(1-zeta*zeta)*t)}
   return {scale:i===42?'1 1':press?String(1-.125*move(16,.6)):(1+.038*move(17,.42))+' '+(1+.044*move(12,.34))}
  })
  el.animate(frames,{duration:700})
 }
 document.addEventListener('pointermove',e=>{
  if(reduced.matches||e.pointerType!=='mouse'||document.documentElement.dataset.skin!=='glass')return
  const el=(e.target as Element).closest<HTMLElement>('.bar,.bookbar,.ratings')
  if(el){
   const box=el.getBoundingClientRect()
   el.style.setProperty('--glint',(e.clientX-box.left)+'px')
   el.style.setProperty('--light-y',(e.clientY-box.top)+'px')
  }
 },{passive:true})
 document.addEventListener('pointerover',spring)
 document.addEventListener('pointerdown',spring)
}
