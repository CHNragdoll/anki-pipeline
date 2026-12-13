import {request} from './session'
type Passage={id:string,size:number[],lines:number[][]}
export type FullSection={writing?:(Passage&{email:boolean})[],translation?:Passage,number:number,kind:'cloze'|'order'|'normal',before:{title?:string,direction?:boolean,src?:Passage,zh?:Passage}[]}
export type Q={full?:FullSection,figure:boolean,lines:Record<string,number[][]>,id:string,title:string,options:string,multi:boolean,material:boolean,answer:boolean,correct:boolean|null,cuts:number[]|null,sizes:Record<string,number[]>}
export type Result={key:string,correct:boolean|null}
export type RecordItem={uid:string,subject:string,year:number,title:string,star:boolean,note:string,correct:boolean|null,edited:string}
export type Sheet={elapsed?:Record<string,number>,score:number,answered:number,subject:string,yr:number,choices:Record<string,string>,flags:string[],seconds:number,position:number,version:number,edited:string,results:Record<string,Result>,id:number}
export type Counts={first_due?:string,total:number,due:number,done:number,upcoming:string|null}
export type Desk={reviews?:Counts,progress:RecordItem[],drafts:Sheet[],reports:Sheet[]}
export async function api(url:string,body?:unknown,method='PUT'){
 const r=await request('/api/'+url,body===undefined?{}:{method,headers:{'Content-Type':'application/json','X-Study':'local'},body:JSON.stringify(body)})
 if(!r.ok)throw Error(r.status===409?(url.startsWith('reviews/')?'卡片已更新，请重新读取':'另一页面已更新本卷，请刷新后继续'):'保存或读取失败，请检查本地服务')
 return r.json()
}
export const clock=(s:number)=>[Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(x=>String(x).padStart(2,'0')).join(':')
export const date=(s:string)=>new Date(s).toLocaleString('zh-CN',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})
export const score=(r:Sheet)=>r.score
