// A thread can span many protected images. Coordinates are fractions of
// each original image, independent of the current wrapping and zoom.
export type Part={owner:string,anchor:string,mode?:"text"|"block"|"rect",option?:string,box?:number[]}
export type Box={uid:string,left:number,top:number,width:number,height:number}
export const selector='.plate,.paperFigure'
const norm=(n:number)=>Math.max(0,Math.min(100000,Math.round(n*100000)))
type Piece={img:HTMLImageElement,para:string|undefined,l:number,r:number,t:number,b:number,x:number,y:number,w:number,h:number}
type Area={owner:string,id:string,fixed:boolean,runs:Piece[],el:HTMLElement}
export function readAreas(paper:HTMLElement,owners:string[],wanted?:Set<string>){
 const base=paper.getBoundingClientRect(),areas:Area[]=[]
 for(const el of paper.querySelectorAll<HTMLElement>(selector)){
  const block=el.closest<HTMLElement>('.question,.english-material')
  if(!block)continue
  const owner=owners[Number(block.id.split('-')[1])]
  const src=el.querySelector('img')?.getAttribute('src')?.match(/^\/api\/item\/([^/]+)\/([qampf])\?/)
  if(!owner||!src)continue
  const id='mark:'+src[1]+':'+src[2]
  if(wanted&&!wanted.has(id))continue
  const runs:Piece[]=[]
  for(const img of el.querySelectorAll('img')){
   const rect=img.getBoundingClientRect(),clip=img.parentElement!.getBoundingClientRect()
   const l=Math.max(rect.left,clip.left),r=Math.min(rect.right,clip.right)
   const t=Math.max(rect.top,clip.top),b=Math.min(rect.bottom,clip.bottom)
   if(r<=l||b<=t)continue
   runs.push({img,para:img.closest<HTMLElement>('[data-para]')?.dataset.para,l:l-base.left,r:r-base.left,t:t-base.top,b:b-base.top,
    x:rect.left-base.left,y:rect.top-base.top,w:rect.width,h:rect.height})
  }
  if(runs.length)areas.push({owner,id,runs,el,fixed:el.matches('.paperFigure')||!el.querySelector('span')})
 }
 return areas
}
export function paint(areas:Area[],parts:Part[],uid:string){
 const boxes:Box[]=[]
 for(const {anchor,owner,mode} of parts){
  const id=anchor.split(':').slice(0,3).join(':')
  const [x,y,x2,y2]=anchor.split(':').slice(3).map(Number)
  for(const area of areas){
   if(area.id!==id||owner&&area.owner!==owner)continue
   for(const p of area.runs){
    const X=(v:number)=>p.x+v*p.w/100000,Y=(v:number)=>p.y+v*p.h/100000
    if(Y(y)>p.b||Y(y2)<p.t)continue
    const left=Math.max(p.l,mode==="rect"||area.fixed||Y(y)>=p.t?X(x):p.l)
    const right=Math.min(p.r,mode==="rect"||area.fixed||Y(y2)<=p.b?X(x2):p.r)
    const top=mode==="rect"||area.fixed?Math.max(p.t,Y(y)):p.t,end=mode==="rect"||area.fixed?Math.min(p.b,Y(y2)):p.b
    if(right>left&&end>top)boxes.push({uid,left,top,width:right-left,height:end-top})
   }
  }
 }
 return boxes
}
export type Point={x:number,y:number}
export function nearest(areas:Area[],point:Point,only?:HTMLElement){
 let score=Infinity,area=0,run=0
 for(let i=0;i<areas.length;i++){
  if(only&&areas[i].el!==only)continue
  const rows=areas[i].runs
  for(let j=0;j<rows.length;j++){
   const p=rows[j]
   const dx=Math.max(0,p.l-point.x,point.x-p.r),dy=Math.max(0,p.t-point.y,point.y-p.b)
   const distance=dx*dx+4*dy*dy
   if(distance<score){score=distance;area=i;run=j}
  }
 }
 return {area,run,...point}
}
type Spot=ReturnType<typeof nearest>
// Snap only the two endpoints to clear pixel columns in the visible glyph run.
const masks=new WeakMap<HTMLImageElement,{width:number,ink:boolean[]}>()
function snap(p:Piece,x:number){
 const img=p.img
 if(!img.complete||!img.naturalWidth)return x
 let mask=masks.get(img)
 if(!mask||mask.width!==p.r-p.l){
  const c=document.createElement('canvas')
  c.width=Math.ceil((p.r-p.l)*3);c.height=Math.ceil((p.b-p.t)*3)
  if(!c.width||!c.height||c.height>500)return x
  const ctx=c.getContext('2d')
  if(!ctx)return x
  try{
   ctx.drawImage(img,(p.x-p.l)*3,(p.y-p.t)*3,p.w*3,p.h*3)
   const data=ctx.getImageData(0,0,c.width,c.height).data
   const ink=Array(c.width).fill(false)
   for(let i=0;i<data.length;i+=4)if(data[i+3]>32&&data[i]+data[i+1]+data[i+2]<690)ink[(i/4)%c.width]=true
   mask={width:p.r-p.l,ink};masks.set(img,mask)
  }catch{return x}
 }
 const k=Math.round((x-p.l)*3)
 for(let i=0;i<=24;i++)for(const n of [k+i,k-i]){
  if(!mask.ink[n])return p.l+n/3
 }
 return x
}
export function selection(areas:Area[],start:Spot,end:Spot,tap=false){
 const parts:Part[]=[]
 const reverse=start.area>end.area||start.area===end.area&&(start.run>end.run||start.run===end.run&&start.x>end.x)
 const [a,z]=reverse?[end,start]:[start,end]
 for(let i=a.area;i<=z.area;i++){
  const {id,runs,owner,fixed}=areas[i]
  const paragraph=tap?runs.filter(r=>r.para===runs[a.run].para):null
  const first=paragraph?paragraph[0]:runs[i===a.area?a.run:0]
  const last=paragraph?paragraph[paragraph.length-1]:runs[i===z.area?z.run:runs.length-1]
  let left=i===a.area&&!tap?a.x:first.l,right=i===z.area&&!tap?z.x:last.r
  let top=(first.t+first.b)/2,bottom=(last.t+last.b)/2
  if(fixed){
   if(a.area===z.area){
    top=Math.min(a.y,z.y)-(tap?8:0);bottom=Math.max(a.y,z.y)+(tap?8:0)
    left=a.x-(tap?9:0);right=z.x+(tap?9:0)
   }else{left=first.l;right=last.r;top=first.t;bottom=last.b}
  }
  if(!fixed&&!tap){
   if(i===a.area)left=snap(first,left)
   if(i===z.area)right=snap(last,right)
  }
  left=Math.max(first.l,Math.min(first.r-1,left))
  right=Math.min(last.r,Math.max(last.l+1,right))
  const coords=[norm((left-first.x)/first.w),norm((top-first.y)/first.h),
   norm((right-last.x)/last.w),norm((bottom-last.y)/last.h)]
  if(coords[1]>coords[3])continue
  parts.push({owner,anchor:[id,...coords].join(':')})
 }
 return parts
}

export function blocks(paper:HTMLElement,owners:string[]){
 const base=paper.getBoundingClientRect()
 const all=readAreas(paper,owners)
 return Array.from(paper.querySelectorAll<HTMLElement>('.choices button[aria-pressed],.plate,.paperFigure')).flatMap(el=>{
  const option=el.closest<HTMLElement>('.choices button')
  if(option&&el!==option)return []
  const block=el.closest<HTMLElement>('.question,.english-material')
  if(!block)return []
  const owner=owners[Number(block.id.split('-')[1])]
  const r=el.getBoundingClientRect()
  if(!owner||!r.width||!r.height)return []
  const runs=all.filter(a=>a.el===el||el.contains(a.el))
  const area=runs[0]
  const anchor=area?.fixed?area.id+":0:0:100000:100000":area?selection([area],{area:0,run:0,x:area.runs[0].l,y:0},{area:0,run:area.runs.length-1,x:area.runs[area.runs.length-1].r,y:0})[0]?.anchor:'mark:'+owner+':q:0:0:100000:100000'
  if(!anchor)return []
  const part:Part={owner,anchor,mode:'block',option:option?.getAttribute('aria-label')?.split(' ')[1]||''}
  return [{el,part,box:{uid:'',left:r.left-base.left,top:r.top-base.top,width:r.width,height:r.height}}]
 })
}
export function rectangle(areas:Area[],a:Point,b:Point){
 const parts:Part[]=[]
 for(const area of areas)for(const p of area.runs){
  const l=Math.max(p.l,Math.min(a.x,b.x)),r=Math.min(p.r,Math.max(a.x,b.x))
  const t=Math.max(p.t,Math.min(a.y,b.y)),bottom=Math.min(p.b,Math.max(a.y,b.y))
  if(r-l<1||bottom-t<1)continue
  const coords=[norm((l-p.x)/p.w),norm((t-p.y)/p.h),norm((r-p.x)/p.w),norm((bottom-p.y)/p.h)]
  parts.push({owner:area.owner,mode:'rect',box:[l-Math.min(a.x,b.x),t-Math.min(a.y,b.y),r-l,bottom-t],anchor:[area.id,...coords].join(':')})
 }
 return parts
}
