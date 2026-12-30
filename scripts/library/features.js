'use strict'
document.addEventListener('load',event=>{
  if(event.target instanceof HTMLImageElement) event.target.classList.add('loaded')
},true)
const library = (() => {
  const el = (tag, text) => {
    const node = document.createElement(tag)
    node.textContent = text
    return node
  }
  const get = key => {
    try { return JSON.parse(localStorage.getItem('library.'+key)) } catch { return null }
  }
  const put = (key,value) => {
    try { localStorage.setItem('library.'+key,JSON.stringify(value)) } catch {}
  }
  const ids = key => Array.isArray(get(key)) ? get(key) : []
  const saved = new Set(ids('saved'))
  let recent = ids('recent')
  const themes = ['系统','浅色','深色']
  let theme = Math.max(0,themes.indexOf(get('theme')))
  const toggle = document.getElementById('theme')
  const system = matchMedia('(prefers-color-scheme:dark)')
  function paint() {
    document.documentElement.dataset.theme = (theme===2 || (!theme && system.matches)) ? 'dark' : 'light'
    toggle.textContent = ['◐','☀','☾'][theme]
    toggle.title = '当前配色跟随'+themes[theme]+'，切换到'+themes[(theme+1)%3]
    toggle.setAttribute('aria-label',toggle.title)
  }
  toggle.onclick = () => {theme=(theme+1)%3; put('theme',themes[theme]); paint()}
  system.addEventListener('change',paint)
  paint()

  function favorite(row,callback) {
    const button = el('button','')
    button.className = 'favorite'
    function update() {
      button.textContent = saved.has(row.id) ? '★ 已收藏' : '☆ 收藏'
      button.setAttribute('aria-pressed',saved.has(row.id))
      button.setAttribute('aria-label',button.textContent+' '+row.label)
    }
    update()
    button.onclick = () => {
      if (saved.has(row.id)) saved.delete(row.id)
      else saved.add(row.id)
      put('saved',[...saved])
      update()
      callback()
    }
    return button
  }

  const synonyms = [
    ['数学一','shuxueyi','shuyi','数一','301'],['数学二','shuxueer','shuer','数二','302'],
    ['数学三','shuxuesan','shusan','数三','303'],['政治','zhengzhi','zz','101'],
    ['英语一','yingyuyi','yingyi','英一','201'],['英语二','yingyuer','yinger','英二','204'],
    ['计算机','jisuanji','jsj','408'],['199','guanzong','guanli','管综','管理类'],
    ['396','jingzong','jingji','经综','经济类'],['数学','shuxue'],['英语','yingyu'],
    ['真题','zhenti'],['试卷','shijuan'],['答案','daan'],['速查','sucha'],
    ['详解','xiangjie','jiexi','解析'],['背诵笔记','beisongbiji','biji','笔记'],
    ['手译本','shouyiben','syb'],['做题本','zuotiben'],['大纲','dagang'],['答题卡','datika'],
    ['勘误','kanwu'],['卡包','ankika','kabao'],['红宝书','hongbaoshu'],['刘晓艳','liuxiaoyan']
  ]
  const aliases = new Map(synonyms.flatMap(set=>set.filter(k=>!/^\d+$/.test(k)).map(k=>[k,set[0]])))
  const tokens = new RegExp([...aliases.keys()].sort((a,b)=>b.length-a.length).join('|')+'|\\d{3,4}', 'g')
  function words(query) {
    return query.normalize('NFKC').toLowerCase().replace(/[()]/g,'').replace(/((?:19|20)\d\d)年/g,'$1 ')
      .replace(tokens,token=>' '+(aliases.get(token)||token)+' ').trim().split(/\s+/).filter(Boolean)
  }
  function classify(row) {
    const name = row.label.replace(/[（）]/g,'')
    row.category = ['真题与详解','真题试卷','答案速查','答案详解','答题卡','做题本','考试大纲','手译本','背诵笔记','勘误','Anki'].find(k=>name.includes(k)) || '其他'
    if (row.members) row.category='整包 ZIP'
    row.key = (row.key || '') + name.toLowerCase()+' '+(row.pdf?.years||'')+' '+row.category.toLowerCase()
    for (const set of synonyms) if (set.some(x=>name.includes(x))) row.key+=' '+set.join(' ')
    const years = (row.pdf?.years||name).match(/(?:19|20)\d{2}/g)?.map(Number) || []
    row.year = years.at(-1)||0
    row.start = years[0]||0
    return row
  }

  function filters(all,params,refresh) {
    const kind = document.getElementById('kind'), sort = document.getElementById('sort'), shelf = document.getElementById('shelf')
    all.forEach(classify)
    const nested = all.flatMap(x=>x.members||[]).map(classify)
    for (const key of new Set([...all,...nested].map(r=>r.category))) kind.add(new Option(key,key))
    const controls=[kind,sort,shelf]
    for (const control of controls) {
      control.value=params.get(control.id)||''
      if (control.selectedIndex<0) control.selectedIndex=0
      control.onchange=refresh
    }
    return {
      params:()=>controls.map(c=>[c.id,c.value]),
      shelf,
      resetKind:()=>{kind.value=''},
      select(query,match) {
        const terms=words(query)
        const source=(terms.length || kind.value || shelf.value) ? all.concat(nested) : all
        const hits=source.filter(r=>
          (!match || match(r)) && (!kind.value || kind.value===r.category) &&
          (!shelf.value || (shelf.value==='saved'? saved.has(r.id):recent.includes(r.id))) &&
          terms.every(w=>/^(19|20)\d{2}$/.test(w) ? +w>=r.start && +w<=r.year : r.key.includes(w)))
        if (sort.value==='date') hits.sort((a,b)=>(b.file.date||'').localeCompare(a.file.date||''))
        else if (sort.value) hits.sort((a,b)=>(b[sort.value]||0)-(a[sort.value]||0))
        else if (shelf.value==='recent') hits.sort((a,b)=>recent.indexOf(a.id)-recent.indexOf(b.id))
        else if (terms.length) hits.sort((a,b)=>Number(!!b.parent)-Number(!!a.parent))
        return hits
      }
    }
  }
  function metadata(row,title) {
    if (!row.file?.size) return
    const {date,size} = row.file
    const bytes = size<1048576 ? Math.ceil(size/1024)+' KB' : (size/1048576).toFixed(1)+' MB'
    title.append(el('small',(row.parent?'整包 ':'')+bytes+' · '+date+' 更新'))
  }
  function showDetails(row,anchor) {
    recent=[row.id,...recent.filter(x=>x!==row.id)].slice(0,40)
    put('recent',recent)
    const section = document.querySelector('#results')
    if (row.file?.digest) {
      const info = el('details','')
      info.append(el('summary',(row.parent?'整包 ':'')+'SHA-256 校验值'),el('code',row.file.digest))
      section.append(info)
    }
    const bar=el('div','')
    bar.className='mobile-download'
    bar.append(anchor.cloneNode(true))
    document.body.append(bar)
    document.body.classList.add('with-download')
  }

  function viewer(row,pages,index) {
    const modal=el('dialog','')
    modal.className='viewer'
    modal.innerHTML='<div class="viewer-tools"><button aria-label="缩小">−</button><button aria-label="恢复大小">100%</button><button aria-label="放大">＋</button><button aria-label="关闭预览">×</button></div><div class="canvas"><img></div><div class="paging"><button>上一页</button><span></span><button>下一页</button></div>'
    modal.setAttribute('aria-label',row.label)
    const [minus,reset,plus,close,prev,next]=modal.querySelectorAll('button')
    const canvas=modal.querySelector('.canvas'), img=canvas.firstElementChild
    let scale=1, touch
    function zoom(value) {
      scale=Math.max(1,Math.min(4,value))
      canvas.classList.toggle('zoomed',scale>1)
      const base=Math.min(canvas.clientWidth,canvas.clientHeight*(img.naturalWidth/img.naturalHeight||.707))
      img.style.width=base*scale+'px'
      reset.textContent=Math.round(scale*100)+'%'
      minus.disabled=scale===1
      plus.disabled=scale===4
    }
    function go(n) {
      if(n<0||n>=pages.length)return
      index=n
      const page=pages[n], isCover=page==='cover'
      img.alt=row.label+(isCover?' 封面':' 第 '+page+' 页')
      img.src=sampleURL(row,page)
      modal.querySelector('.paging span').textContent=(isCover?'封面':'原页 '+page)+' · '+(n+1)+' / '+pages.length
      prev.disabled=n===0
      next.disabled=n===pages.length-1
      canvas.scrollTo(0,0)
      zoom(1)
    }
    img.onload=()=>zoom(scale)
    const resize=()=>zoom(scale)
    window.addEventListener('resize',resize)
    minus.onclick=()=>zoom(scale-.5)
    plus.onclick=()=>zoom(scale+.5)
    reset.onclick=()=>zoom(1)
    img.ondblclick=()=>zoom(scale===1?2:1)
    prev.onclick=()=>go(index-1)
    next.onclick=()=>go(index+1)
    modal.onkeydown=e=>{if(e.key==='ArrowLeft')prev.click();if(e.key==='ArrowRight')next.click()}
    canvas.ontouchstart=e=>{touch=e.touches.length===1?e.touches[0]:null}
    canvas.ontouchend=e=>{
      if(!touch||scale!==1)return
      const dx=e.changedTouches[0].clientX-touch.clientX
      if(Math.abs(dx)>Math.max(45,Math.abs(e.changedTouches[0].clientY-touch.clientY)))go(index+(dx<0?1:-1))
    }
    close.onclick=()=>modal.close()
    modal.onclose=()=>{window.removeEventListener('resize',resize);modal.remove()}
    document.body.append(modal)
    modal.showModal()
    go(index)
  }
  return {favorite,filters,metadata,showDetails,viewer}
})()

library.news = async (items,group,detail,repo) => {
  if(group && !detail) return
  const feed = document.getElementById('feed')
  const url = new URL('news.json',document.getElementById('library-features').src)
  const data = await fetch(url).then(r=>r.json()).catch(()=>({}))
  function entry(row,kind) {
    const a=document.createElement('a')
    const meta=document.createElement('small')
    a.href=row.id ? './resources/'+row.id+'/' : repo+'/'+kind+'/'+row.number
    a.textContent=row.title||row.label
    meta.textContent=(row.state ? (row.state==='closed'?'已关闭':'未关闭')+' · ' : '')+row.date
    a.append(meta)
    if(row.id && !detail) {
      const entry=document.createElement('article'),tools=document.createElement('span')
      tools.dataset.interactionSlot=row.parent||row.id;entry.append(a,tools)
      return entry
    }
    return a
  }
  if (detail) {
    const id=items[0].parent || detail
    const core=id==='annual2027.core'
    const math=id==='annual2027.mathErrata' || (core && (!items[0].parent || items[0].label.includes('数学')))
    const english=core && (!items[0].parent || /英语[（(]?一/.test(items[0].label))
    const tags=id.startsWith('annual2027') ? (/management199|cs408|economics396/.test(id) ? [125] : math ? [130] : []) :
      id.startsWith('politics.') ? [87,98] : id.startsWith('economics396.') ? [57,59,62] : []
    const notices=(data.issues||[]).filter(r=>tags.includes(r.number))
    const box=document.getElementById('related')
    const history = document.createElement('section')
    history.className='revisions'
    const title=document.createElement('h2')
    title.textContent='版本与勘误'
    history.append(title)
    if(items[0].file?.date) history.append('当前附件更新于 '+items[0].file.date)
    const versions=items[0].file?.versions || []
    if(versions.length){
      const list=document.createElement('details')
      const summary=document.createElement('summary')
      summary.textContent='历史附件记录'
      list.append(summary)
      for(const version of versions){
        const line=document.createElement('p')
        line.textContent=version.date+' · '+version.name
        list.append(line)
      }
      history.append(list)
    }
    for(const notice of notices) history.append(entry(notice,'issues'))
    function errata(subject,label){
      const pdf=document.createElement('a')
      pdf.href='../../resources/annual2027.'+subject+'Errata/'
      pdf.textContent='查看'+label+'勘误记录 PDF →'
      history.append(pdf)
    }
    if(!detail.endsWith('Errata')){
      if(math) errata('math','数学')
      if(english) errata('english','英语一')
      if(id==='annual2027.management199') errata('management199','管综')
    }
    const more=document.createElement('a')
    more.href=repo+'/issues?q='+encodeURIComponent('is:issue '+items[0].label.split(' · ')[0])
    more.textContent='查找相关反馈 ↗'
    history.append(more)
    box.prepend(history)
    return
  }
  data.announcements=Array.isArray(data.announcements)?data.announcements:[]
  let reveal=null
  function announcementEntry(row){
    const entry=document.createElement('article')
    entry.className='announcement-entry';entry.dataset.announcement=row.key
    const h=document.createElement(announcementURL(row.href)?'a':'strong')
    h.className='announcement-title';h.textContent=row.title
    if(h.tagName==='A')h.href=announcementURL(row.href)
    entry.append(h)
    const meta=document.createElement('div');meta.className='announcement-meta'
    const source=document.createElement('span');source.textContent=(row.source==='site'?'站内公告':'GitHub 公告')+(row.category&&row.category!=='公告'?' · '+row.category:'')
    const date=document.createElement('time');date.dateTime=row.created_at;date.textContent=row.date
    meta.append(source,date)
    if(row.source==='site'&&row.discussion){
      const related=document.createElement('a');related.href=repo+'/discussions/'+row.discussion;related.textContent='关联讨论 #'+row.discussion;meta.append(related)
    }
    entry.append(meta)
    if(row.summary){const p=document.createElement('p');p.textContent=row.summary;entry.append(p)}
    return entry
  }
  data.updates=items.filter(x=>x.file?.date).map(x=>({...x,date:x.file.date})).sort((a,b)=>b.date.localeCompare(a.date))
  function load(key) {
    const tabs=document.querySelectorAll('[data-feed]')
    for(const tab of tabs)tab.setAttribute('aria-pressed',tab.dataset.feed===key)
    const rows=(key==='discussions' ? data.announcements.filter(announcementActive) : data[key])||[]
    feed.replaceChildren()
    let shown=0
    const more=document.createElement('button')
    more.textContent='显示更多'
    function append() {
      more.remove()
      for(const r of rows.slice(shown,shown+6))feed.append(key==='discussions'?announcementEntry(r):entry(r,key))
      shown+=6
      if (shown<rows.length) feed.append(more)
      document.dispatchEvent(new Event('library:interactions'))
    }
    more.onclick=append
    append()
    if(key==='discussions'&&reveal){
      while(shown<rows.length&&!Array.from(feed.children).some(n=>n.dataset.announcement===reveal))append()
      const target=Array.from(feed.children).find(n=>n.dataset.announcement===reveal)
      if(target){target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView?.({block:'nearest'})}
      reveal=null
    }
    if(!rows.length&&key==='discussions'){
      const empty=document.createElement('p');empty.textContent=data.discussionSyncAvailable===false?'讨论公告暂未同步，可前往 GitHub 查看。':'暂无公告。';feed.append(empty)
    }
    const footer=document.createElement('a')
    footer.href=repo+'/'+(key==='issues'?'issues/new/choose':key==='updates'?'releases':'discussions')
    footer.textContent=key==='issues'?'提交问题 ↗':key==='updates'?'查看发行页 ↗':'查看全部讨论 ↗'
    document.querySelector('.feed-link')?.remove()
    feed.before(footer)
    footer.className='feed-link'
  }
  document.querySelectorAll('[data-feed]').forEach(tab=>tab.onclick=()=>{
    document.querySelector('.feed-link')?.remove()
    load(tab.dataset.feed)
  })
  load('discussions')
  startAnnouncementCarousel(data,key=>{reveal=key;load('discussions')})
  let expiryTimer, activeIds=data.announcements.filter(announcementActive).map(r=>r.key).join(",")
  const expire=()=>{
    clearTimeout(expiryTimer)
    const ids=data.announcements.filter(announcementActive).map(r=>r.key).join(",")
    if(ids!==activeIds){activeIds=ids;if(document.querySelector('[data-feed=discussions][aria-pressed=true]'))load('discussions');document.dispatchEvent(new Event('library:announcement-expiry'))}
    const next=data.announcements.map(r=>Date.parse(r.expires_at)).filter(t=>t>Date.now()).sort((a,b)=>a-b)[0]
    if(next)expiryTimer=setTimeout(expire,Math.min(next-Date.now()+100,2147480000))
  }
  const expirySchedule=()=>{const next=data.announcements.map(r=>Date.parse(r.expires_at)).filter(t=>t>Date.now()).sort((a,b)=>a-b)[0];if(next)expiryTimer=setTimeout(expire,Math.min(next-Date.now()+100,2147480000))}
  expirySchedule();window.addEventListener('pagehide',()=>clearTimeout(expiryTimer));window.addEventListener('pageshow',event=>{if(event.persisted)expire()});document.addEventListener('visibilitychange',()=>{if(!document.hidden)expire()})
}


// Homepage-only announcement carousel. No unselected item is auto-promoted.
function startAnnouncementCarousel(data, jump) {
  const box=document.getElementById('announcement-carousel')
  if(!box)return
  const all=Array.isArray(data.carousel)?data.carousel:[]
  if(!all.length||all.length>5)return
  let rows=all.filter(announcementActive)
  if(!rows.length)return
  box.hidden=false
  const link=box.querySelector('.announcement-slide'), count=box.querySelector('.announcement-count')
  const prev=box.querySelector('[data-slide=previous]'), next=box.querySelector('[data-slide=next]')
  const pause=box.querySelector('[data-slide=pause]'), live=box.querySelector('.announcement-sr')
  const motion=typeof matchMedia==='function'?matchMedia('(prefers-reduced-motion: reduce)'):null
  let index=0, timer, manualPause=Boolean(motion?.matches), hovered=false, focused=false
  if(rows.length===1)box.querySelector('.announcement-controls').hidden=true
  function stop(){clearTimeout(timer)}
  function arm(){
    stop()
    if(rows.length>1&&!manualPause&&!hovered&&!focused&&!document.hidden&&!motion?.matches)timer=setTimeout(()=>{show(index+1);arm()},6500)
  }
  function show(n){
    if(!rows.length)return
    index=(n+rows.length)%rows.length
    const row=rows[index]
    link.textContent=row.title
    link.href=announcementURL(row.href)||'#news'
    link.onclick=event=>{
      if(announcementURL(row.href))return
      event.preventDefault(); jump(row.key)
    }
    count.textContent=(index+1)+' / '+rows.length
  }
  function syncPause(){
    pause.textContent=manualPause?'播放':'暂停'
    pause.setAttribute('aria-label',manualPause?'播放公告轮播':'暂停公告轮播')
    pause.setAttribute('aria-pressed',String(manualPause))
    pause.disabled=Boolean(motion?.matches)
    if(pause.disabled){pause.textContent='已关闭自动轮播';pause.setAttribute('aria-label','系统减少动态效果：自动轮播已关闭')}
  }
  function move(dir){show(index+dir);if(live&&rows.length)live.textContent='公告 '+(index+1)+' / '+rows.length+'：'+rows[index].title;arm()}
  prev.onclick=()=>move(-1);next.onclick=()=>move(1)
  pause.onclick=()=>{manualPause=!manualPause;syncPause();arm()}
  box.addEventListener('mouseenter',()=>{hovered=true;stop()})
  box.addEventListener('mouseleave',()=>{hovered=false;arm()})
  box.addEventListener('focusin',()=>{focused=true;stop()})
  box.addEventListener('focusout',event=>{if(!box.contains(event.relatedTarget)){focused=false;arm()}})
  document.addEventListener('visibilitychange',arm)
  motion?.addEventListener?.('change',()=>{if(motion.matches)manualPause=true;syncPause();arm()})
  document.addEventListener('library:announcement-expiry',()=>{const current=rows[index]?.key;rows=all.filter(announcementActive);box.hidden=!rows.length;box.querySelector('.announcement-controls').hidden=rows.length<2;if(!rows.length){stop();return}const n=rows.findIndex(r=>r.key===current);show(n>=0?n:0);arm()})
  window.addEventListener('pagehide',stop)
  window.addEventListener('pageshow',arm)
  show(0);syncPause();arm()
}

function announcementHost(host){return /^(?:[a-z0-9-]+[.])+[a-z]{2,63}$/i.test(host)&&!/(?:[.]local|[.]internal|[.]localhost)$/i.test(host)&&host.toLowerCase()!=='stats.dad.ac.cn'}
function announcementActive(row){return row&&typeof row.title==='string'&&(!row.expires_at||Date.parse(row.expires_at)>Date.now())}

function announcementURL(value) {
  // Defense in depth: no HTML injection or arbitrary protocols from static JSON.
  if(typeof value!=='string'||!value||/[\\\x00-\x20\x7f]/.test(value))return ''
  if(value.startsWith('/')&&!value.startsWith('//'))return new URL(value,'https://kaoyan.dad.ac.cn').href
  try{
    const url=new URL(value)
    return value.startsWith('https://')&&url.protocol==='https:'&&!url.username&&!url.password&&(!url.port||url.port==='443')&&announcementHost(url.hostname)?url.href:''
  }catch{return ''}
}

function startExamClock(clock) {
  const deadline = Date.parse(clock.querySelector('time').dateTime)
  const timer = clock.querySelector('[role=timer]')
  let timeout
  function tick() {
    clearTimeout(timeout)
    if (document.hidden) return
    const ms = deadline - Date.now()
    if (ms <= 0) {
      timer.textContent = '已到预计时间'
      return
    }
    const seconds = Math.ceil(ms / 1000)
    const digits = [86400, 3600, 60, 1].map((unit,i) => {
      const n = Math.floor(seconds / unit)
      return i ? String(n % (i === 1 ? 24 : 60)).padStart(2,'0') : String(n)
    })
    timer.textContent = digits[0]+' 天 '+digits.slice(1).join(':')
    timeout = setTimeout(tick, ms % 1000 || 1000)
  }
  document.addEventListener('visibilitychange', tick)
  window.addEventListener('pageshow', tick)
  tick()
}
const clock = document.querySelector('.exam-clock')
if (clock) startExamClock(clock)
