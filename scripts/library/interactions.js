/* One stable resource, one count. Download links are never intercepted here. */
(() => {
  'use strict'
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
  const legacy = (location.hostname === 'chnragdoll.github.io' || local) && location.pathname.startsWith('/anki-pipeline/')
  if (!local && !legacy && location.hostname !== 'kaoyan.dad.ac.cn') return
  const origin = local ? location.origin : 'https://kaoyan.dad.ac.cn'
  const allowed = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/
  const data = new Map(), states = new Map(), busy = new Set(), pending = new Set(), mounted = new Set()
  const base = '/api/interactions/'
  let channel=null
  try {if(!legacy && typeof BroadcastChannel==='function') channel=new BroadcastChannel('library-interactions-v1')} catch {}
  const broadcast=id=>{try{channel?.postMessage(id)}catch{}}

  const format = n => n.toLocaleString('zh-CN')
  function el(tag,text,cls) {
    const e = document.createElement(tag)
    if (text != null) e.textContent = text
    if (cls) e.className = cls
    return e
  }
  const detailUrl = id => new URL('/resources/' + encodeURIComponent(id) + '/#resource-comments',origin).href
  function returnUrl() {
    const path = legacy ? location.pathname.slice('/anki-pipeline'.length) : location.pathname
    return new URL(path + location.search + location.hash, origin).href
  }
  async function request(path,{method='GET',body,token}={}) {
    const headers = {Accept:'application/json'}
    if (method !== 'GET') {
      if (legacy) throw Error('read_only')
      headers['Content-Type']='application/json'
      if (token) headers['X-CSRF-Token']=token
    }
    const r = await fetch(origin+base+path,{
      method,headers,body:body == null ? undefined : JSON.stringify(body),
      credentials:legacy?'omit':'same-origin',cache:'no-store',referrerPolicy:'no-referrer',
      signal:typeof AbortSignal.timeout==='function' ? AbortSignal.timeout(12000) : undefined
    })
    let value
    try {value = await r.json()} catch {throw Error('unavailable')}
    if (!r.ok) throw Error(typeof value.error === 'string' ? value.error : 'unavailable')
    return value
  }
  function valid(item) {
    return item && ['likes','comments'].every(k => Number.isSafeInteger(item[k]) && item[k]>=0) && typeof item.liked === 'boolean'
  }
  function paint(id) {
    const item=data.get(id), state=states.get(id), waiting=busy.has(id)
    for (const box of mounted) {
      if (!box.isConnected) {mounted.delete(box);continue}
      if (box.dataset.interactionSlot!==id) continue
      const like=box.querySelector('[data-ri-like]'), thread=box.querySelector('[data-ri-thread]')
      const error=box.querySelector('.ri-error')
      const n=item?format(item.likes):'—', nc=item?format(item.comments):'—'
      like.querySelector('.ri-like-heart').textContent=item?.liked?'♥':'♡'
      like.querySelector('.ri-like-count').textContent=n
      like.setAttribute('aria-label',(legacy?'前往新官网点赞':item?.liked?'撤销点赞':'点赞')+'，'+(item?n+' 个赞':'数量暂不可用'))
      like.setAttribute('aria-pressed', String(!!item?.liked))
      if (!legacy) like.disabled=!item || waiting || state==='failed'
      thread.textContent='评论 '+nc
      thread.setAttribute('aria-label','查看这份资料的评论，'+(item?nc+' 条':'数量暂不可用'))
      error.textContent=state==='failed'?'互动暂不可用 · 重试':''
      error.hidden=state!=='failed'
    }
  }
  async function fetchBatch(ids) {
    ids.forEach(id=>pending.add(id))
    try {
      const payload=await request('summary?ids='+encodeURIComponent(ids.join(',')))
      for (const id of ids) {
        const item=payload?.items?.[id]
        if (valid(item)) {data.set(id,item); states.set(id,'ready')}
        else states.set(id,'failed')
      }
    } catch {ids.forEach(id=>states.set(id,'failed'))}
    finally {ids.forEach(id=>{pending.delete(id);paint(id)})}
  }
  async function refresh(id,notify=false) {
    if(!allowed.test(id))return
    if(!pending.has(id))await fetchBatch([id])
    if(notify)broadcast(id)
  }
  if(channel) channel.onmessage=e=>{if(typeof e.data==='string'&&data.has(e.data))refresh(e.data)}
  window.addEventListener('pageshow',e=>{if(e.persisted){states.clear();scan()}})
  // Only a successful mutation animates the clicked instance. A summary fetch,
  // failed request, or another copy of the same slot never pretends to be a tap.
  function animateFeedback(button,liked,countChanged) {
    if(!button?.isConnected || (typeof matchMedia==='function' && matchMedia('(prefers-reduced-motion: reduce)').matches))return
    const heart=button.querySelector('.ri-like-heart'), count=button.querySelector('.ri-like-count')
    const ease='cubic-bezier(.22,.8,.3,1)'
    try {
      for(const node of [heart,count])for(const a of node.getAnimations?.()||[])a.cancel()
      heart.animate?.(liked?[
        {transform:'scale(.90)'},{transform:'scale(1.25)',offset:.42},{transform:'scale(1)'}
      ]:[
        {transform:'scale(1.05)'},{transform:'scale(.92)',offset:.45},{transform:'scale(1)'}
      ],{duration:liked?300:190,easing:ease})
      if(countChanged) count.animate?.([
        {transform:'translateY('+(liked?'2px':'-2px')+')',opacity:.8},
        {transform:'translateY('+(liked?'-1px':'1px')+')',opacity:1,offset:.55},
        {transform:'translateY(0)',opacity:1}
      ],{duration:liked?240:190,easing:ease})
    } catch {} // Animation support must never affect the count or the download.
  }
  async function toggle(id,button) {
    if (!data.has(id)||busy.has(id)) return
    busy.add(id); paint(id)
    const liked=!data.get(id).liked
    let feedback=null
    try {
      const put=() => request('likes/'+encodeURIComponent(id),{method:'PUT',body:{liked}})
      let item
      try {item=await put()} catch(e) {
        if(e.message!=='voter_required') throw e
        await refresh(id); item=await put()
      }
      if(!valid(item)) throw Error('invalid_response')
      const before=data.get(id)
      if(before.liked!==item.liked && item.liked===liked)
        feedback={liked:item.liked,countChanged:before.likes!==item.likes}
      data.set(id,item); states.set(id,'ready'); broadcast(id)
    } catch {states.set(id,'failed')}
    finally {
      busy.delete(id);paint(id)
      if(feedback)animateFeedback(button,feedback.liked,feedback.countChanged)
    }
  }
  function mount(box) {
    if (mounted.has(box)) return
    const id=box.dataset.interactionSlot
    if (!allowed.test(id)) return
    mounted.add(box);box.classList.add('ri-toolbar')
    const like=el(legacy?'a':'button',null,'ri-like')
    like.dataset.riLike=''
    const heart=el('span','♡','ri-like-heart'), count=el('span','—','ri-like-count')
    heart.setAttribute('aria-hidden','true');count.setAttribute('aria-hidden','true')
    like.append(heart,' ',count)
    if(legacy) {like.href=returnUrl();like.title='在新官网打开当前页面，再点赞'}
    else {like.type='button';like.onclick=()=>toggle(id,like);like.title='喜欢这份资料；再次点击可撤销'}
    const thread=el('a',null,'ri-thread')
    thread.dataset.riThread=''
    const panel=document.getElementById('resource-comments')
    const onThread=panel?.dataset.slot===id
    thread.href=onThread?'#resource-comments':(legacy?(local?location.origin:'https://chnragdoll.github.io')+'/anki-pipeline/resources/'+encodeURIComponent(id)+'/#resource-comments':detailUrl(id))
    if(onThread) thread.onclick=()=>{panel.open=true}
    const retry=el('button',null,'ri-error')
    retry.type='button';retry.onclick=()=>refresh(id)
    const dot=el('span','·','ri-sep');dot.setAttribute('aria-hidden','true')
    box.replaceChildren(like,dot,thread,retry)
    paint(id)
  }
  let queued=false
  function scan() {
    // A generator marker is separate from analytics: likes do not count as downloads.
    for (const a of document.querySelectorAll('a[data-interaction-download]')) {
      if (!a.textContent.trim() && a.querySelector('img.download-badge')) continue
      if (a.nextElementSibling?.dataset.interactionSlot===a.dataset.interactionDownload) continue
      const box=el('span');box.dataset.interactionSlot=a.dataset.interactionDownload;a.after(box)
    }
    const ids=new Set()
    for (const box of document.querySelectorAll('[data-interaction-slot]')) {
      const id=box.dataset.interactionSlot
      if (!allowed.test(id)) continue
      mount(box)
      if (!states.has(id) && !pending.has(id)) ids.add(id)
    }
    // Sequential batches on first visit avoid racing the anonymous identity cookie.
    const list=Array.from(ids)
    if(queued)return
    queued=true
    ;(async()=>{try{for(let i=0;i<list.length;i+=80) {
      const page=list.slice(i,i+80).filter(x=>!pending.has(x)&&!states.has(x))
      if(page.length) await fetchBatch(page)
    }}finally {queued=false
      if(Array.from(document.querySelectorAll('[data-interaction-slot]')).some(x=>allowed.test(x.dataset.interactionSlot)&&!states.has(x.dataset.interactionSlot)&&!pending.has(x.dataset.interactionSlot))) scan()
    }})()
  }
  window.ResourceInteractions=Object.freeze({el,request,refresh,legacy,local,detailUrl,returnUrl})
  document.addEventListener('library:interactions',scan)
  scan()
})()
