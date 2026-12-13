() => Array.from(document.querySelectorAll('article'), article=>{
 const ref=article.getBoundingClientRect(),range=new Range(),tokens=[]
 let block=0
 function add(rect,attach=false,space=false){
   if(rect.width>0&&rect.height>0)tokens.push([rect.left-ref.left,rect.top-ref.top,rect.right-ref.left,rect.bottom-ref.top,block,attach,space])
 }
 function visit(node){
   if(node.nodeType===3){
    for(const m of node.data.matchAll(/[A-Za-z0-9]+(?:['’.-][A-Za-z0-9]+)*|\s+|./gu)){
     const x=m[0]
     if(x.includes('\n')&&getComputedStyle(node.parentElement).whiteSpace.startsWith('pre'))block++
     range.setStart(node,m.index);range.setEnd(node,m.index+x.length)
     for(const r of range.getClientRects())add(r,/^[,.?!;:、。，：；？！）】”’％)\]]/u.test(x),/^\s/.test(x))
    }
    return
   }
   if(node.nodeType!==1||node.matches('template,script,style,[hidden]'))return
   if(node.matches('br')){block++;return}
   const boundary=getComputedStyle(node).display==='block'
   if(boundary)block++
   if(node.matches('.katex,.katex-display')){
     // A KaTeX inline span may wrap after a relation or binary operator.
     // Its union rectangle covers unrelated text on both physical lines.
     const bases=node.querySelectorAll('.katex-html > .base')
     if(!bases.length)add(node.getBoundingClientRect())
     let part=null
     const fragments=[]
     for(const base of bases){
       const r=base.getBoundingClientRect()
       if(!r.width)continue
       // A base is an atomic inline-block. A reset of x means physical wrap.
       if(part&&r.left>=part.right-1&&r.right-part.left<=280){
         part.right=r.right;part.top=Math.min(part.top,r.top);part.bottom=Math.max(part.bottom,r.bottom)
       }else{
         part={left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height}
         fragments.push(part)
       }
     }
     fragments.forEach((rect,i)=>{
       add(rect)
       if(i&&rect.left<fragments[i-1].right-1)tokens[tokens.length-1].push(true)
     })
   }else if(node.matches('pre.pdfcode')){
     range.selectNodeContents(node)
     const area=node.getBoundingClientRect(),r=range.getBoundingClientRect()
     tokens.push([area.left-ref.left,area.top-ref.top,Math.min(area.right,r.right+2)-ref.left,area.bottom-ref.top,-1,false,false])
   }else if(node.matches('.english .blank,table,svg,img,pre,canvas,hr'))add(node.getBoundingClientRect())
   else node.childNodes.forEach(visit)
   if(boundary)block++
 }
 visit(article)
 return tokens
})
