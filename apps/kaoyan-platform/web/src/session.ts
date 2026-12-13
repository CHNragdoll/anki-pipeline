let pending:Promise<Response>|undefined
export function renewReader(){
 return pending??=fetch('/reader-session',{headers:{'X-Study':'local'},cache:'no-store'})
   .finally(()=>{pending=undefined})
}

export async function request(url:string, init?:RequestInit){
 const response=await fetch(url,init)
 // A guard rejection occurs before the handler can make any changes.
 if(response.status===401 && (await renewReader()).ok)return fetch(url,init)
 return response
}
