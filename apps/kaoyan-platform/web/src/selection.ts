export const blockSelector='.math-run,.para,.chapter,.topic,.point,.section,.title,.summary,.tag,td,th,.book-leaf>img'
export const unitSelector='svg.letter,.math-run>svg,img.eq'
export const units=(el:Element)=>Array.from(el.querySelectorAll<SVGSVGElement|HTMLImageElement>(unitSelector))
export type Spot={i:number,x:number}
export type Run=ReturnType<typeof units>[number]

// Coordinates are in thousandths of a reflow unit. Never store screen pixels.
export function nearest(nodes:Run[],x:number,y:number):Spot{
 let score=Infinity,i=0,offset=0
 for(let j=0;j<nodes.length;j++){
  const el=nodes[j],box=el.getBoundingClientRect()
  if(!box.width||!box.height)continue
  const dx=Math.max(0,box.left-x,x-box.right),dy=Math.max(0,box.top-y,y-box.bottom)
  const distance=dx*dx+dy*dy*4
  if(distance>=score)continue
  score=distance;i=j
  const fraction=Math.max(0,Math.min(1,(x-box.left)/box.width))
  offset=Math.max(0,Math.min(1,(x-box.left)/box.width))
  if(!distance)break
 }
 const el=nodes[i]
 const em=el.getBoundingClientRect().width/parseFloat(getComputedStyle(el).fontSize)
 return {i,x:Math.round(1000*snap(el,offset,em))}
}
export function rangeKey(nodes:Run[],start:Spot,end:Spot){
 let [a,b]=start.i<end.i||start.i===end.i&&start.x<=end.x?[start,end]:[end,start]
 if(a.x===1000)a={i:a.i+1,x:0}
 if(!b.x)b={i:b.i-1,x:1000}
 if(b.i<a.i||a.i===b.i&&a.x>=b.x)return ''
 const prefix=nodes[a.i].closest<HTMLElement>('[data-anchor]')?.dataset.anchor
 return prefix?[prefix,a.i,a.x,b.i,b.x].join(':'):''
}
export function slices(nodes:Run[],id:string){
 const [,,,a,x,b,y]=id.split(':').map(Number)
 if(!nodes[a]||!nodes[b])return []
 return nodes.slice(a,b+1).map((el,k)=>({el,left:k===0?x/10:0,right:k+a===b?y/10:100}))
}
export function highlight(nodes:Run[],id:string,color:string){
 for(const {el,left,right} of slices(nodes,id)){
  const fill='linear-gradient(to right,transparent '+left+'%,'+color+' '+left+'% '+right+'%,transparent '+right+'%)'
  el.style.backgroundImage=fill+(el.dataset.marks?', '+el.style.backgroundImage:'')
  el.dataset.marks=[id,el.dataset.marks].filter(Boolean).join(' ')
 }
}
export function clearMarks(root:Element){
 root.querySelectorAll<HTMLElement>('[data-marks]').forEach(el=>{el.style.removeProperty('background-image');delete el.dataset.marks})
}
// For mixed font sizes, align to nearby clear columns in the painted run.
// Only the two endpoints need this transient mask, never the entire page.
function snap(el:Run,fraction:number,em:number){
 const fallback=Math.round(fraction*Math.max(1,Math.round(em)))/Math.max(1,Math.round(em))
 if(!(el instanceof SVGSVGElement)||el.matches('.letter'))return fallback
 const v=el.viewBox.baseVal
 if(el.querySelector('image')||v.height>52||!v.width)return fraction
 const canvas=document.createElement('canvas')
 const w=canvas.width=Math.min(1800,Math.ceil(em*60))
 const h=canvas.height=Math.ceil(w*v.height/v.width)
 if(h>320||!h||!w)return fraction
 const ctx=canvas.getContext('2d',{willReadFrequently:true})
 if(!ctx)return fallback
 ctx.scale(w/v.width,h/v.height)
 ctx.translate(-v.x,-v.y)
 for(const path of el.querySelectorAll('path')){
  ctx.save()
  const t=path.transform.baseVal
  for(let i=0;i<t.numberOfItems;i++){
   const m=t.getItem(i).matrix
   ctx.transform(m.a,m.b,m.c,m.d,m.e,m.f)
  }
  ctx.fill(new Path2D(path.getAttribute('d')||''))
  ctx.restore()
 }
 const pixels=ctx.getImageData(0,0,w,h).data
 const free=(x:number)=>{
  for(let i=x*4+3;i<pixels.length;i+=4*w)if(pixels[i]>12)return false
  return true
 }
 const center=Math.round(w*fraction)
 for(let d=0;d<=Math.ceil(.6*w/em);d++){
  for(const x of [center+d,center-d]){
   if(x<=0)return 0
   if(x>=w)return 1
   if(free(x)&&free(x-1))return x/w
  }
 }
 return fraction
}
