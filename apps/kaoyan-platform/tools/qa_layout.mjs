// Execute the production Vue geometry computation for every loaded slice.
import {readFileSync} from 'node:fs'
import ts from '../web/node_modules/typescript/lib/typescript.js'
import assert from 'node:assert/strict'
const source=readFileSync('web/src/Plate.vue','utf8').split('const layout=computed(()=>{')[1].split('\n})')[0]
const compute=new Function('p','width',ts.transpile(source,{target:ts.ScriptTarget.ES2022}))
const get=async path=>{
 const res=await fetch('http://127.0.0.1:'+process.argv[2]+'/api/drill'+path)
 assert(res.ok);return res.json()
}
const papers=await get('')
let total=0,checks=0,missing=0,ns=0,fail=[]
for(const [s,ys] of Object.entries(papers)){
 let count=0
 for(const [year,n] of Object.entries(ys)){
  const records=await get('/'+s+'/'+year);assert.equal(records.length,n);ns++
  for(const r of records){
   count++;if(!r.answer)missing++
   for(const side of ['q','a','m']){
    if(side==='a'&&!r.answer||side==='m'&&!r.material)continue
    let cuts=side==='q'&&r.cuts?[0,...r.cuts]:[0,1]
    if(cuts.length>2)assert.equal(cuts.length,r.options.length+2)
    for(let i=1;i<cuts.length;i++){
     const p={lines:r.lines[side],size:r.sizes[side],top:cuts[i-1],end:cuts[i]}
     for(const w of [278,348,549,550,692,813]){
      let value=w-(i>1?36:side==='a'?24:0)
      const result=compute(p,{value})
      if(!result){fail.push([s,r.title,r.id,side,i]);break}
      const {height,pieces}=result
      assert(height>0&&pieces.length>0)
      let last=null
      for(const v of pieces){
       assert(v.h>0&&v.w>0&&v.top>=0&&v.top+v.h<=height+.01)
       assert(v.code||v.left+v.w<=value+.01)
       assert(v.x>=0&&v.y>=0&&v.x+v.w<=p.size[0]*v.scale+.02&&v.y+v.h<=p.size[1]*v.scale+.02,r.id)
       if(last)assert(v.top>=last.top+last.h-.01||v.left>=last.left+last.w-.01,r.id)
       last=v
      }
      checks++
     }
    }
   }
  }
 }
 total+=count;console.log(s,Object.keys(ys).length,count)
}
console.log({ns,total,checks,missing,failed:fail.length},fail.slice(0,5))
assert.equal(fail.length,0)
