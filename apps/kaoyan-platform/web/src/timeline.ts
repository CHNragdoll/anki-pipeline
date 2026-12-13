import {ref,onUnmounted} from 'vue'
export function stamp(s:string){
 return new Date(s).toLocaleString('sv-SE',{timeZone:'Asia/Shanghai'})
}
export function useClock(){
 const now=ref(Date.now())
 const id=window.setInterval(()=>now.value=Date.now(),1000)
 onUnmounted(()=>clearInterval(id))
 return now
}
export function relative(s:string,now:number){
 const delta=now-Date.parse(s)
 const t=Math.floor(Math.abs(delta)/1000)
 const d=Math.floor(t/86400),h=Math.floor(t/3600)%24,m=Math.floor(t/60)%60
 return (delta>=0?'已逾期 ':'还剩 ')+(d?d+' 天 ':'')+(h?h+' 小时 ':'')+(m?m+' 分钟 ':!d&&!h?t%60+' 秒':'')
}
