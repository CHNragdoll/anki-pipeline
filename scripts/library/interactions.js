/* One stable resource, one count. Download links are never intercepted here. */
(() => {
  'use strict'
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
  const legacy = (location.hostname === 'chnragdoll.github.io' || local) && location.pathname.startsWith('/anki-pipeline/')
  if (!local && !legacy && location.hostname !== 'kaoyan.dad.ac.cn') return
  const origin = local ? location.origin : 'https://kaoyan.dad.ac.cn'
  const allowed = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/
  const data = new Map(), states = new Map(), busy = new Map(), pending = new Set(), mounted = new Set(), revisions = new Map()
  const base = '/api/interactions/'
  const feedbacks=new Map()
  const reducedMotion=typeof matchMedia==='function'?matchMedia('(prefers-reduced-motion: reduce)'):null
  let activePage=true
  let channel=null
  try {if(!legacy && typeof BroadcastChannel==='function') channel=new BroadcastChannel('library-interactions-v1')} catch {}
  const broadcast=id=>{try{channel?.postMessage(id)}catch{}}

  // The summary cache is confirmed data only. A pending intent is deliberately
  // separate: the heart can react immediately without guessing a download/like count.
  const revision=id=>revisions.get(id)||0
  const advance=id=>revisions.set(id,revision(id)+1)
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
    const desired=waiting?busy.get(id):!!item?.liked, failed=state==='failed'&&!waiting
    for (const box of mounted) {
      if (!box.isConnected) {stopFeedback(box.querySelector('[data-ri-like]'));mounted.delete(box);continue}
      if (box.dataset.interactionSlot!==id) continue
      const like=box.querySelector('[data-ri-like]'), thread=box.querySelector('[data-ri-thread]')
      const error=box.querySelector('.ri-error')
      const n=item?format(item.likes):'—', nc=item?format(item.comments):'—'
      like.querySelector('.ri-like-heart').textContent=desired?'♥':'♡'
      like.querySelector('.ri-like-count').textContent=n
      const action=legacy?'前往新官网点赞':waiting?(desired?'正在点赞':'正在撤销点赞'):(desired?'撤销点赞':'点赞')
      like.setAttribute('aria-label',action+'，'+(item?n+(waiting?' 个已确认的赞':' 个赞'):'数量暂不可用'))
      like.setAttribute('aria-pressed',String(desired))
      if(waiting)like.setAttribute('aria-busy','true')
      else like.removeAttribute('aria-busy')
      if (!legacy) like.disabled=!item || waiting || failed
      thread.querySelector('.ri-thread-count').textContent=nc
      thread.setAttribute('aria-label','查看这份资料的评论，'+(item?nc+' 条':'数量暂不可用'))
      error.textContent=failed?'互动暂不可用 · 重试':''
      error.hidden=!failed
    }
  }
  async function fetchBatch(ids) {
    const requested=new Map(ids.map(id=>[id,revision(id)]))
    ids.forEach(id=>pending.add(id))
    try {
      const payload=await request('summary?ids='+encodeURIComponent(ids.join(',')))
      for (const id of ids) {
        // An older GET must not undo a newer completed mutation.
        if(revision(id)!==requested.get(id))continue
        const item=payload?.items?.[id]
        if (valid(item)) {
          if(!busy.has(id)&&data.has(id)&&data.get(id).liked!==item.liked)stopSlotFeedback(id)
          data.set(id,item); states.set(id,'ready')
        }
        else states.set(id,'failed')
      }
    } catch {ids.forEach(id=>{if(revision(id)===requested.get(id))states.set(id,'failed')})}
    finally {ids.forEach(id=>{pending.delete(id);paint(id)})}
  }
  async function refresh(id,notify=false) {
    if(!allowed.test(id))return
    if(!pending.has(id))await fetchBatch([id])
    if(notify)broadcast(id)
  }
  if(channel) channel.onmessage=e=>{if(typeof e.data==='string'&&data.has(e.data))refresh(e.data)}
  function stopFeedback(button) {
    const record=feedbacks.get(button)
    if(!record)return
    feedbacks.delete(button)
    clearTimeout(record.timer)
    for(const animation of record.animations)try{animation.cancel()}catch{}
    record.burst?.remove()
  }
  function stopSlotFeedback(id) {
    for(const box of mounted)if(box.dataset.interactionSlot===id)stopFeedback(box.querySelector('[data-ri-like]'))
  }
  const stopAllFeedback=()=>{for(const button of feedbacks.keys())stopFeedback(button)}
  window.addEventListener('pagehide',()=>{activePage=false;stopAllFeedback()})
  window.addEventListener('pageshow',e=>{activePage=true;if(e.persisted){states.clear();scan()}})
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')stopAllFeedback()})
  reducedMotion?.addEventListener?.('change',e=>{if(e.matches)stopAllFeedback()})

  // Feedback starts at the click, not the HTTP acknowledgement. The count can
  // gently move, but its text always stays at the latest server-confirmed total.
  // Only the clicked instance animates. The request response never replays it.
  function animateFeedback(button,liked) {
    if(!button?.isConnected || !activePage || document.visibilityState==='hidden' || reducedMotion?.matches)return
    const heart=button.querySelector('.ri-like-heart'), count=button.querySelector('.ri-like-count')
    if(typeof heart?.animate!=='function')return
    stopFeedback(button)
    const record={animations:[],burst:null,timer:0}
    feedbacks.set(button,record)
    const animate=(node,frames,timing)=>{
      if(typeof node?.animate!=='function')return null
      const animation=node.animate(frames,timing)
      record.animations.push(animation)
      return animation
    }
    const ease='cubic-bezier(.22,.8,.3,1)'
    try {
      animate(heart,liked?[
        {transform:'scale(.73) rotate(-10deg)'},
        {transform:'scale(1.38) rotate(7deg)',offset:.34},
        {transform:'scale(.93) rotate(-3deg)',offset:.61},
        {transform:'scale(1.07)',offset:.80},
        {transform:'scale(1)'}
      ]:[
        {transform:'scale(1.08)'},{transform:'scale(.79)',offset:.43},{transform:'scale(1)'}
      ],{duration:liked?430:190,easing:ease})
      animate(count,liked?[
        {transform:'translateY(7px) scale(.86)',opacity:.26},
        {transform:'translateY(-2px) scale(1.06)',opacity:1,offset:.57},
        {transform:'translateY(0) scale(1)',opacity:1}
      ]:[
        {transform:'translateY(-4px) scale(.94)',opacity:.6},
        {transform:'translateY(0) scale(1)',opacity:1}
      ],{duration:liked?320:190,easing:ease})
      if(liked) {
        const burst=el('span',null,'ri-burst')
        // Offset geometry is measured in CSS pixels instead of viewport
        // coordinates so scrolling, zoom and the flex layout stay attached.
        burst.style.left=heart.offsetLeft+heart.offsetWidth/2+'px'
        burst.style.top=heart.offsetTop+heart.offsetHeight/2+'px'
        burst.setAttribute('aria-hidden','true')
        record.burst=burst;button.append(burst)
        for(let i=0;i<8;i++) {
          const particle=el('span',null,'ri-particle')
          particle.dataset.shape=i%2?'dot':'ray'
          // Unanimated particles must be invisible. WAAPI's default fill:none
          // otherwise restores the static colored bar at the heart center
          // between its final frame and the layer's fallback cleanup.
          particle.style.opacity='0'
          burst.append(particle)
          const angle=i*45-90, radians=angle*Math.PI/180, far=i%2?27:23
          const transform=(radius,scale)=>'translate(-50%, -50%) translate('+
            (Math.cos(radians)*radius).toFixed(2)+'px, '+(Math.sin(radians)*radius).toFixed(2)+
            'px) rotate('+angle+'deg) scale('+scale+')'
          const animation=animate(particle,[
            {transform:transform(4,.45),opacity:0},
            {transform:transform(11,1.12),opacity:1,offset:.22},
            {transform:transform(far,1),opacity:.76,offset:.68},
            {transform:transform(far+5,.32),opacity:0}
          ],{duration:440+(i%3)*24,easing:'cubic-bezier(.15,.65,.3,1)',fill:'forwards'})
          // Lock the finished transparent frame, then detach individually.
          // The fallback timer still cleans the layer and cancelled handles.
          animation?.addEventListener?.('finish',()=>particle.remove(),{once:true})
        }
      }
      // Clear the layer and owned WAAPI handles even when a browser throttles
      // animation events or the page rerenders before an animation finishes.
      record.timer=setTimeout(()=>{if(feedbacks.get(button)===record)stopFeedback(button)},liked?570:240)
    } catch {stopFeedback(button)} // Animation must never affect the download/count.
  }
  async function toggle(id,button) {
    if(!data.has(id)||busy.has(id)||states.get(id)!=='ready')return
    const liked=!data.get(id).liked
    stopSlotFeedback(id)
    advance(id);busy.set(id,liked);paint(id)
    // This runs synchronously in the click handler, prior even to starting fetch.
    animateFeedback(button,liked)
    try {
      const put=()=>request('likes/'+encodeURIComponent(id),{method:'PUT',body:{liked}})
      let item
      try {item=await put()} catch(e) {
        if(e.message!=='voter_required')throw e
        await refresh(id);item=await put()
      }
      if(!valid(item))throw Error('invalid_response')
      if(item.liked!==liked)stopSlotFeedback(id)
      data.set(id,item);states.set(id,'ready');broadcast(id)
    } catch {
      // A failed request restores the last server-confirmed state and clears
      // any optimistic visual effect. The existing retry control is preserved.
      stopSlotFeedback(id);states.set(id,'failed')
    } finally {
      advance(id);busy.delete(id);paint(id)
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
    thread.title='查看这份资料的评论'
    const ns='http://www.w3.org/2000/svg',bubble=document.createElementNS(ns,'svg'),outline=document.createElementNS(ns,'path')
    bubble.setAttribute('viewBox','0 0 24 24');bubble.setAttribute('class','ri-thread-icon');bubble.setAttribute('aria-hidden','true');bubble.setAttribute('focusable','false')
    outline.setAttribute('d','M21 11.5a8.5 8.5 0 0 1-8.5 8.5H5l1.8-4.2A8.5 8.5 0 1 1 21 11.5Z')
    bubble.append(outline)
    const total=el('span','—','ri-thread-count');total.setAttribute('aria-hidden','true')
    thread.append(bubble,' ',total)
    const panel=document.getElementById('resource-comments')
    const onThread=panel?.dataset.slot===id
    thread.href=onThread?'#resource-comments':(legacy?(local?location.origin:'https://chnragdoll.github.io')+'/anki-pipeline/resources/'+encodeURIComponent(id)+'/#resource-comments':detailUrl(id))
    const retry=el('button',null,'ri-error')
    retry.type='button';retry.onclick=()=>refresh(id)
    box.replaceChildren(like,thread,retry)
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
