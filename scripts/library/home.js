'use strict'
const $ = selector => document.querySelector(selector)
const {items, previews, updated, group, detail, titles} = JSON.parse($('#catalog').textContent)
const repo = $('.github').href
const subjects = {
  math: ['考研数学', '高等数学 线性代数', '301 / 302 / 303', '#285ce4', '<path d="M4 20h16M6 4v18M8 16Q12 3 15 10T22 5"/>'],
  politics: ['思想政治理论', '考研政治', '101', '#cc4942', '<path d="M2 9h20L12 3ZM5 12v6m5-6v6m4-6v6m5-6v6M3 21h18"/>'],
  english: ['考研英语', '外语', '201 / 204', '#7851c6', '<path d="M1 18 7 5l6 13M3 14h8m11-3v7m0-3.5a3.5 3.5 0 1 0 0 .1"/>'],
  cs408: ['计算机专业基础', '计算机学科专业基础综合', '408', '#138669', '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3"/>'],
  management199: ['管理类综合能力', '管综', '199', '#c87713', '<path d="M4 20V11h4v9m2 0V4h4v16m2 0V8h4v12M2 20h20"/>'],
  economics396: ['经济类综合能力', '经综', '396', '#147f9c', '<path d="M3 4v16h18M6 15l5-6 4 3 6-8m-6 0h6v6"/>']
}
const annualNames = {
  'annual2027.core':'数政英', 'annual2027.management199':'199 管综',
  'annual2027.cs408':'408 计算机', 'annual2027.economics396':'396 经综'
}
const aliases = {
  redbook2028:'考研英语 顺序版 28红宝书', redbook2028shuffle:'考研英语 随机版 28红宝书',
  'annual2027.cs408':'408 计算机学科专业基础综合 4份PDF',
  'annual2027.economics396':'396 经济类综合能力 4份PDF',
  math1:'301 数一 数学一', math2:'302 数二 数学二', math3:'303 数三 数学三',
  english1:'201 英一 英语一', english2:'204 英二 英语二', politics:'101 政治',
  'annual2027.core':'数政英 数学一 数学二 数学三 数一 数二 数三 英语一 英语二 英一 英二 政治 301 302 303 201 204 101 26份PDF',
  'annual2027.englishErrata':'英语一 英一 201 Text 3 勘误',
  'annual2027.management199':'199 管理类综合能力 5份PDF', 'annual2027.management199Errata':'199 管理类综合能力'
}
const types = [...Object.keys(annualNames).map(id => id.split('.')[1]),'management199Errata','mathErrata','englishErrata','questions','answers','answer-details','solutions','hand-translation','study-notes-2027','a4-adaptive','a4-2','a4-3','a5-1','anki','syllabus']
const compact = s => s.normalize('NFKC').toLowerCase().replace(/[\s·、（）()_-]/g,'')
for (const item of items) {
  const [prefix,type] = item.id.split('.')
  item.subject = prefix.replace(/^(english|math)\d$/, '$1')
  item.type = type
  item.prefix = prefix
  const name = annualNames[item.id]
  if (item.group === 'annual2027' && !item.parent) item.label = '2027 真题与详解 · ' + (name ? name+' · '+item.members.length+' 份 PDF' : item.label.replace('2027 ', ''))
  item.key = compact([item.label,item.pdf?.years,aliases[prefix],aliases[item.id],subjects[item.subject]?.[0],subjects[item.subject]?.[1],
    /^(redbook|liux)/.test(prefix) ? '英语词汇' : '',type === 'anki' ? '卡包' : '',type === 'syllabus' ? '考纲' : '',item.id].join(' '))
}
items.sort((a,b) => {
  if (a.prefix.startsWith('redbook') && b.prefix.startsWith('redbook')) {
    const recency = Number(b.prefix.slice(7,11)) - Number(a.prefix.slice(7,11))
    if (recency) return recency
  }
  return a.prefix.localeCompare(b.prefix) || types.indexOf(a.type)-types.indexOf(b.type)
})
function matches(row, group) {
  return row.groups ? row.groups.includes(group) : row.group === group
}
const arrow = '<svg class="icon" viewBox="0 0 24 24"><path d="M4 12h16m-7-7 7 7-7 7"/></svg>'
const download = '<svg class="icon" viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></svg>'
const format = n => n.toLocaleString('zh-CN')
function homepage() {
$('#subjects').replaceChildren()
$('#extras').replaceChildren()
for (const [key,[name,desc,code,color,icon]] of Object.entries(subjects)) {
  // Cross-listed answer sheets keep their own download totals.
  const rows = items.filter(r => matches(r,key) && r.group !== 'sheet')
  const total = rows.every(r => Number.isFinite(r.count)) ? format(rows.reduce((sum,r)=>sum+r.count,0))+' 次下载' : ''
  $('#subjects').insertAdjacentHTML('beforeend',`<a href="./catalog/${key}/" style="--accent:${color}">
    <span class="tile"><svg class="icon" viewBox="0 0 24 24">${icon}</svg></span>
    <span class="text"><b>${name}</b><small>${code}</small></span>${arrow}
    <span class="meta">${rows.length} 份资料 <span>${download} ${total}</span></span></a>`)
}
for (const key of ['annual2027','workbooks','sheet','anki','review','syllabus']) {
  const name = titles[key]
  $('#extras').insertAdjacentHTML('beforeend',`<a href="./catalog/${key}/">${name} ${arrow}</a>`)
}
$('#total').textContent = items.length
}
function watchDownloads(refresh) {
  const stamp = $('#stamp')
  const local = ['localhost','127.0.0.1','[::1]'].includes(location.hostname)
  const base = new URL('.', document.getElementById('library-features').src)
  const key = 'anki-pipeline:downloads:' + base.pathname
  let latest = Date.parse(updated) || 0
  let busy = false
  function status(offline=false) {
    stamp.textContent = latest ? '下载统计更新于 '+new Date(latest).toLocaleString('zh-CN')+(offline?'（离线数据）':'') : '暂无下载统计'
  }
  function apply(data) {
    const time = Date.parse(data?.updated)
    if (!time || time <= latest || !data.counts) return
    const rows = items.flatMap(item => [item,...(item.members || [])])
    let changed = false
    for (const row of rows) {
      const value = data.counts[row.parent || row.id]
      if (!Number.isSafeInteger(value) || value < 0) return
    }
    for (const row of rows) {
      const value = data.counts[row.parent || row.id]
      if (row.count !== value) changed = true
      row.count = value
    }
    latest = time
    if (changed) refresh()
    try { localStorage.setItem(key,JSON.stringify(data)) } catch {}
  }
  async function sync() {
    if (busy || document.hidden) return
    busy = true
    try {
      // Local previews can predate the publication of the compact JSON feed.
      const url = local ? new URL($('#catalog').dataset.site) : new URL('downloads.json',base)
      url.searchParams.set('v',Math.floor(Date.now()/300000))
      const response = await fetch(url,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(10000)})
      if (!response.ok) throw Error('downloads')
      if (local) {
        const catalog = JSON.parse((await response.text()).split('id="catalog">')[1].split('</script>')[0])
        apply({updated:catalog.updated,counts:Object.fromEntries(catalog.items.map(r=>[r.id,r.count]))})
      } else apply(await response.json())
      status()
    } catch { status(true) }
    finally { busy = false }
  }
  try { apply(JSON.parse(localStorage.getItem(key))) } catch {}
  status()
  sync()
  setInterval(sync,300000)
  document.addEventListener('visibilitychange',sync)
  window.addEventListener('online',sync)
}
installTouchFeedback()
library.news(items,group,detail,repo)
if (group === 'featured') $('#stamp').remove()
else if (group) watchDownloads(collection())
else {
  homepage()
  watchDownloads(homepage)
}

function viewSwitch(container, bar, key) {
  const toggle = $('#view-switch').content.firstElementChild.cloneNode(true)
  bar.append(toggle)
  function select(mode) {
    container.dataset.mode = mode
    for (const button of toggle.children) {
      button.setAttribute('aria-pressed',button.dataset.mode === mode)
    }
  }
  select(history.state?.[key] === 'grid' ? 'grid' : 'list')
  let motionTimer
  toggle.onclick = event => {
    const mode = event.target.closest('button')?.dataset.mode
    if (!mode || mode === container.dataset.mode) return
    clearTimeout(motionTimer)
    delete container.dataset.viewMotion
    // Animate an intentional view change on any input device, not a
    // hover/modality change or the initial layout.
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
      container.dataset.viewMotion = 'on'
      motionTimer = setTimeout(() => delete container.dataset.viewMotion, 300)
    }
    select(mode)
    history.replaceState({...history.state,[key]:mode},'')
  }
}

// Mobile browsers can delay :active until they decide a gesture is a tap.
// Show feedback on the touched control immediately; never claim the gesture.
function installTouchFeedback() {
  const targets = 'a.resource-link, a.book-cover, a.zip-icon, button.zip-icon, a.deck-icon, button.deck-icon, .features a, .members a, .leaves a, .view-switch button, .trial button, .viewer button, a[data-download-slot]'
  const artwork = '.book-cover, .zip-icon, .deck-icon, .features a > img, .members a'
  const root = document.documentElement
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const passive = {capture:true, passive:true}
  function touchPointer(e) { return e.pointerType === 'touch' || e.pointerType === 'pen' }
  function modality(e) {
    if (e.pointerType === 'mouse') {
      if (root.dataset.motionInput) delete root.dataset.motionInput
    } else if (touchPointer(e) && root.dataset.motionInput !== 'touch') {
      root.dataset.motionInput = 'touch'
    }
  }
  document.addEventListener('pointerover', modality, passive)
  document.addEventListener('pointermove', e => {
    if (e.pointerType === 'mouse' && root.dataset.motionInput) modality(e)
  }, passive)

  let active = null, confirmed = null, pending = null, startedArtwork = null
  function artworkOf(target) {
    // Featured recommendations are a single link, including its artwork.
    const card = target.closest?.('.features a')
    if (card) return card.querySelector('img, .deck-icon')
    const element = target.closest?.(artwork)
    return element && (!element.matches('.members a') || target.closest('img')) ? element : null
  }
  function clear() {
    if (!active) return
    active.element.removeAttribute('data-touch-pressed')
    active.events.abort()
    active = null
  }
  function mark(element, row, on) {
    element.toggleAttribute('data-touch-motion',on)
    if (row && row !== element) {
      row.toggleAttribute('data-touch-motion',on)
      row.dispatchEvent(new Event('library:touch-motion'))
    }
  }
  function stop() {
    if (!pending) return
    const {element,row,timer} = pending
    pending = null
    clearTimeout(timer)
    mark(element,row,false)
  }
  function interrupt() { confirmed = null; clear(); stop() }
  function ordinary(event) {
    return event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey
  }
  function consume(element) {
    const valid = confirmed?.element === element && performance.now()-confirmed.time <= 800
    confirmed = null
    return valid
  }
  function play(element) {
    if (reduced.matches) return
    stop()
    const row = element.closest('.resource-row, .zip-row, .deck-row')
    const duration = element.matches('.deck-icon') ? 890 : element.matches('.zip-icon') ? 580 : 270
    mark(element,row,true)
    pending = {element,row,x:scrollX,y:scrollY,timer:setTimeout(stop,duration)}
  }

  document.addEventListener('pointerdown', e => {
    modality(e)
    const art = touchPointer(e) && artworkOf(e.target)
    const element = art && art.closest('.features a') ? art : e.target.closest?.(targets)
    startedArtwork = art ? {element:art,time:performance.now()} : null
    confirmed = null
    stop()
    if (active) { clear(); return } // Another point cancels a pinch.
    if (!e.isPrimary || e.button !== 0 || !touchPointer(e)) return
    if (!element || element.matches(':disabled, [aria-disabled="true"]')) return
    const events = new AbortController(), options = {capture:true, passive:true, signal:events.signal}
    active = {element,events}
    element.setAttribute('data-touch-pressed','')
    const moved = p => Math.hypot(p.clientX-e.clientX,p.clientY-e.clientY)>8
    document.addEventListener('pointermove', move => {
      if (move.pointerId === e.pointerId && moved(move)) clear()
    }, options)
    document.addEventListener('pointerup', up => {
      if (up.pointerId !== e.pointerId) return
      if (!moved(up)) {
        confirmed = {element,time:performance.now()}
        if (startedArtwork) startedArtwork.time = confirmed.time
      }
      clear()
    }, options)
    document.addEventListener('pointercancel', cancel => { if (cancel.pointerId === e.pointerId) clear() }, options)
  }, passive)
  document.addEventListener('click', event => {
    const origin = startedArtwork
    startedArtwork = null
    if (event.defaultPrevented || !ordinary(event)) return
    // Some touch browsers retarget the final click to the enclosing anchor.
    // Preserve only this known art-origin tap, not the other link text.
    const fromArt = origin && performance.now()-origin.time <= 800 ? origin.element : null
    const element = artworkOf(event.target) || (fromArt && event.target === fromArt.closest('a') ? fromArt : null)
    if (!element) return
    // Other resource artwork remains a hover-style visual preview on touch;
    // featured cards are the exception and activate the native link.
    // Title/description/read/download links and real mouse/keyboard or
    // modified activations retain the original native link behavior.
    const touchClick = event.detail !== 0 && (touchPointer(event) || root.dataset.motionInput === 'touch' || confirmed?.element === element || fromArt === element)
    if (touchClick) {
      root.dataset.motionInput = 'touch'
      // A recommendation tap starts its cover motion in the same event as
      // native navigation. Never wait for animation or require a second tap.
      const featured = element.closest('.features a')
      const tapped = consume(element)
      if (featured && tapped) {
        play(element)
        return
      }
      if (featured && !fromArt) return
      event.preventDefault()
      if (tapped) play(element)
      return
    }
    if (element.matches('button.zip-icon,button.deck-icon')) play(element)
  })
  document.addEventListener('scroll', event => {
    // A transformed recommendation cover can create an internal scroll in
    // its overflow:hidden card (especially when the link receives focus).
    // That is not a swipe of the page and must not swallow the confirmed tap.
    const cover = pending?.element
    if (cover?.matches('.features a > img') && event.target === cover.closest('.features a') &&
        scrollX === pending.x && scrollY === pending.y) return
    interrupt()
  }, passive)
  document.addEventListener('wheel', interrupt, passive)
  document.addEventListener('keydown', interrupt, passive)
  document.addEventListener('contextmenu', interrupt, passive)
  document.addEventListener('visibilitychange', interrupt, passive)
  // Capture can see individual controls losing focus during a tap on the
  // next cover. Only losing the browser window itself interrupts the tap.
  window.addEventListener('blur', event => { if (event.target === window) interrupt() }, passive)
  window.addEventListener('pagehide', interrupt, passive)
  reduced.addEventListener('change', event => {
    if (event.matches) stop()
    for (const button of document.querySelectorAll('button.zip-icon,button.deck-icon')) button.disabled = event.matches
  })
}

function animateZip(row, svg) {
  const rails = svg.querySelectorAll('.rail')
  const gap = svg.querySelector('.opening')
  const pull = svg.querySelector('.pull')
  const handle = svg.querySelector('.handle')
  const teeth = svg.querySelector('.teeth')
  // The catalog recreates its rows on filter changes. One shared preference
  // listener can reset connected rows without keeping removed ones alive.
  if (!animateZip.motion) {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)')
    const resets = new WeakMap()
    reduced.addEventListener('change', event => {
      if (event.matches) for (const row of document.querySelectorAll('.zip-row')) resets.get(row)?.()
    })
    animateZip.motion = {reduced, resets}
  }
  const {reduced, resets} = animateZip.motion
  let progress = 0, goal = 0, frame = null, hover = false, focus = false, tapped = false
  const pieces = Array.from({length:14}, () => {
    const tooth = document.createElementNS(svg.namespaceURI,'path')
    teeth.append(tooth)
    return tooth
  })
  function draw(p) {
    const y = 8 + 23*p
    // Each tooth stays locked until the slider passes its height.
    const spread = h => p * 9 * Math.max(0,(y-h)/(y-3)) ** 1.5
    const rail = sign => {
      const x = 25 + 4*sign
      return 'M'+(x+sign*spread(3))+' 3 Q'+x+' '+(y+3)/2+' '+x+' '+y+' V43'
    }
    rails[0].setAttribute('d',rail(-1))
    rails[1].setAttribute('d',rail(1))
    gap.setAttribute('d', 'M'+(25-spread(3))+' 3 Q25 '+y+' 25 '+y+' Q25 '+y+' '+(25+spread(3))+' 3Z')
    pieces.forEach((tooth,i) => {
      const h = 4+i*2.9, sign = i%2 ? 1 : -1
      tooth.setAttribute('d','M'+(25+sign*(4+spread(h)))+' '+h+'h'+(-sign*5))
    })
    pull.setAttribute('transform','translate(25 '+y+')')
    handle.setAttribute('transform','rotate('+(-23*Math.sin(p*Math.PI*2)*Math.sin(p*Math.PI))+')')
  }
  function cancel() {
    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
  }
  function reset() {
    cancel()
    hover = focus = tapped = false
    goal = 0
    if (progress !== 0) draw(0)
    progress = 0
  }
  function move() {
    if (reduced.matches) { reset(); return }
    const to = Number(hover || focus || tapped)
    if (goal === to) return
    goal = to
    cancel()
    if (progress === to) return
    const start = performance.now(), from = progress
    function step(now) {
      frame = null
      if (!row.isConnected || reduced.matches) { reset(); return }
      const t = Math.min(1, Math.max(0,now-start)/(to ? 430 : 340))
      progress = from+(to-from)*t*t*(3-2*t)
      draw(progress)
      if (t<1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
  }
  draw(0)
  resets.set(row, reset)
  row.addEventListener('library:touch-motion', () => { tapped = row.hasAttribute('data-touch-motion'); move() })
  // Test the actual pointer, not just the primary device (hybrid tablets).
  row.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') { hover = true; move() } })
  row.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') { hover = false; move() } })
  row.addEventListener('pointerdown', e => { if (e.pointerType !== 'mouse') reset() })
  row.addEventListener('pointercancel', reset)
  row.addEventListener('focusin', e => { focus = e.target.matches(':focus-visible') && !e.target.matches('button.zip-icon'); move() })
  row.addEventListener('focusout', e => {
    if (!row.contains(e.relatedTarget)) { focus = false; move() }
  })
}

function quickFilters(group, rows) {
  const options = new Map()
  function add(label, match) {
    if (rows.some(match) && !rows.every(match)) options.set(label, match)
  }
  if (group === 'math') {
    for (const [i,name] of ['数学一','数学二','数学三'].entries())
      add(name, row => row.prefix === 'math'+(i+1))
  }
  if (group === 'english' || group === 'translation') {
    for (const [i,name] of ['英语一','英语二'].entries())
      add(name, row => row.prefix === 'english'+(i+1) || row.type === 'english-'+(i+1))
    add('词汇', row => /^(redbook|liux)/.test(row.prefix))
    add('手译本', row => row.category === '手译本')
  }
  if (subjects[group] || group === 'all') {
    add('真题', row => ['questions','answers','answer-details','solutions'].includes(row.type) || !!row.members)
    for (const label of ['背诵笔记','做题本','答题卡','Anki','手译本','考试大纲']) {
      if (group === 'english' && ['Anki','手译本'].includes(label)) continue
      add(label, row => row.category === label)
    }
  }
  if (['sheet','workbooks','syllabus','anki'].includes(group)) {
    for (const [key,[,,code]] of Object.entries(subjects)) {
      add(({math:'数学',politics:'政治',english:'英语'})[key] || code, row => matches(row,key))
    }
    add('其他', row => !Object.keys(subjects).some(key => matches(row,key)))
  }
  if (group === 'annual2027') {
    add('数政英', row => row.id.startsWith('annual2027.core') || row.id === 'annual2027.mathErrata' || row.id === 'annual2027.englishErrata')
    for (const [id,name] of Object.entries(annualNames)) {
      if (id !== 'annual2027.core') add(name, row => row.id.startsWith(id))
    }
    add('勘误', row => row.id.endsWith('Errata'))
  }
  return options
}

function collection() {
const filter = $('#filter')
const params = new URLSearchParams(location.search)
let segment = params.get('tab') || ''
filter.value = params.get('q') || ''
function link(label,url) {
  const a = document.createElement('a')
  a.textContent = label
  a.href = url
  return a
}
const rows = items.filter(row => matches(row,group))
const descriptions = {
  notes:'2027 版 · 715 页，按科目、章节和考点编排，附插图、总结与考试大纲。',
  translation:'2000—2026 年 · 英语一 957 页，英语二 900 页。含逐句手译、阅读复盘和英译汉专项，适合 A4 打印。'
}
if (!detail && descriptions[group]) $('#description').textContent = descriptions[group]
if (detail && rows[0].parent) {
  const parent = rows[0].parent
  const name = annualNames[parent]
  $('#description').textContent = '收录于 2027 '+name+' ZIP，下载包含整包资料。'
  $('.crumb').lastChild.remove()
  $('.crumb').append(' / ',link(name+'整包','../../resources/'+parent+'/'),' / 资料详情')
}
$('#controls').hidden = !!detail
const filters = library.filters(rows,params,refresh)
  const related = $('#related')
  related.innerHTML = '<h2>相关链接</h2>'
  if (detail) {
    related.append(link('查看'+titles[group]+' →','../../catalog/'+group+'/'))
    related.append(link('GitHub 发行页 ↗',rows[0].url.split('/download/')[0]+'/tag/'+rows[0].url.split('/download/')[1].split('/')[0]))
  }
  if (group === 'notes' || group === 'translation') related.append(link('发布公告 ↗',repo+'/discussions/'+(group==='notes'?80:95)))
  if (['cs408','economics396'].includes(group)) related.append(link('2027 真题与详解 · 回忆版 →','../../resources/annual2027.'+group+'/'))
  if (group === 'politics') related.append(link('政治背诵笔记 →','../../catalog/notes/'))
  if (group === 'english') related.append(link('英语手译本 →','../../catalog/translation/'))
  if (!detail && !subjects[group] && !previews[group]) related.append(link('浏览全部科目 →','../../'))
  related.append(link('问题反馈 ↗',repo+'/issues/new/choose'))
  if (subjects[group] || ['workbooks','sheet'].includes(group)) {
    related.append(link('浏览专题与实页预览 ↗','../../'+(group==='sheet'?'answer-sheets':group)+'/'))
  }
  if (group === 'annual2027') {
    for (const [name,path] of [['发布公告','discussions/126'],['数学勘误','issues/130'],['199、408、396 题面核对','issues/125']]) related.append(link(name+' ↗',repo+'/'+path))
  }
  if (previews[group] && !detail) {
    const gallery = document.createElement('div')
    for (const [index,path] of previews[group].entries()) {
      const a = link('','../../'+path)
      a.target = '_blank'
      const img = new Image()
      img.alt = $('h1').textContent+'实页预览 '+(index+1)
      img.src = a.href
      img.loading = 'lazy'
      a.append(img)
      gallery.append(a)
    }
    related.insertAdjacentHTML('beforeend','<h2>实页预览</h2>')
    related.append(gallery)
  }
  $('#tabs').replaceChildren()
  const options = quickFilters(group,rows)
  if (!options.has(segment)) segment = ''
  if (options.size) for (const label of ['全部',...options.keys()]) {
    const tab = document.createElement('button')
    tab.textContent = label
    tab.onclick = () => {
      segment = label==='全部' ? '' : label
      filters.resetKind()
      refresh()
    }
    $('#tabs').append(tab)
  }
  if (!detail) viewSwitch($('#results').parentElement,$('#browse-bar'),'catalogMode')
  refresh()
function refresh() {
  const url = new URL(location.href)
  for (const [key,value] of [['tab',segment],['q',filter.value],...filters.params()]) {
    if (value) url.searchParams.set(key,value)
    else url.searchParams.delete(key)
  }
  if (url.href !== location.href) history.replaceState(history.state,'',url)
  for (const tab of $('#tabs').children) tab.setAttribute('aria-pressed',tab.textContent===(segment||'全部'))
  const rows = detail ? items : filters.select(filter.value,options.get(segment))
  const list = $('#results')
  list.replaceChildren()
  if (!rows.length) list.textContent = '没有匹配的资料，请尝试其他关键词。'
  for (const row of rows) {
    const div = document.createElement('div')
    const title = document.createElement('div')
    if (detail) title.textContent = 'GitHub Releases · '+row.url.split('.').pop().toUpperCase()
    else {
      const entry = link(row.label,'../../resources/'+row.id+'/')
      entry.className = 'resource-link'
      div.classList.add('resource-row')
      title.append(entry)
    }
    if (!row.pdf && row.url.endsWith('.zip')) {
      const badge = detail ? document.createElement('button') : link('','../../resources/'+row.id+'/')
      badge.className = 'zip-icon'
      badge.setAttribute('aria-label',detail ? '播放 ZIP 拉链动画' : row.label+' ZIP')
      if (detail) { badge.type = 'button'; badge.disabled = matchMedia('(prefers-reduced-motion: reduce)').matches }
      badge.append($('#zip-icon').content.cloneNode(true))
      div.classList.add('zip-row')
      div.prepend(badge)
      animateZip(div,badge.querySelector('svg'))
    }
    if (row.url.endsWith('.apkg')) {
      const deck = detail ? document.createElement('button') : link('','../../resources/'+row.id+'/')
      deck.className = 'deck-icon'
      deck.setAttribute('aria-label',detail ? '播放 Anki 卡包动画' : row.label)
      if (detail) { deck.type = 'button'; deck.disabled = matchMedia('(prefers-reduced-motion: reduce)').matches }
      deck.append($('#deck-art').content.cloneNode(true))
      div.classList.add('deck-row')
      div.prepend(deck)
    }
    const count = document.createElement('small')
    count.dataset.downloadCount = row.parent || row.id
    count.textContent = Number.isFinite(row.count) ? format(row.count)+' 次下载' : '暂无下载统计'
    if (row.pdf) {
      const cover = link('',detail ? sampleURL(row,'cover') : '../../resources/'+row.id+'/')
      cover.className = 'book-cover'
      const img = new Image()
      img.src = sampleURL(row,'cover')
      img.alt = row.label+' 封面'
      img.loading = 'lazy'
      cover.append(img)
      div.prepend(cover)
      const metadata = document.createElement('span')
      metadata.className = 'book-period'
      metadata.textContent = row.pdf.years+' · '+row.pdf.total+' 页'
      title.append(metadata)
    }
    if (row.parent) count.prepend('整包 · ')
    library.metadata(row,title)
    title.append(count)
    const interactions = document.createElement('span')
    interactions.dataset.interactionSlot = row.parent || row.id
    title.append(interactions)
    title.append(library.favorite(row,()=>{if(filters.shelf.value==='saved')refresh()}))
    const a = link(row.parent ? '下载整包 ZIP' : '下载 '+row.url.split('.').pop().toUpperCase(),row.url)
    a.dataset.downloadSlot = row.parent || row.id
    a.insertAdjacentHTML('afterbegin',download)
    div.append(title,a)
    list.append(div)
    if (detail) {
      library.showDetails(row,a)
      if (row.pdf) list.append(reader(row))
    }
  }
  if (group === 'annual2027') {
    for (const row of rows) {
      if (!row.members) continue
      const section = document.createElement('section')
      section.className = 'package'
      const heading = document.createElement('h2')
      heading.textContent = annualNames[row.id]+' · '+row.members.length+' 份 PDF 预览'
      const bar = document.createElement('div')
      bar.className = 'package-bar'
      bar.append(heading)
      viewSwitch(section,bar,row.id)
      section.append(bar)
      const grid = document.createElement('div')
      grid.className = 'members'
      for (const member of row.members) {
        const card = link('','../../resources/'+member.id+'/')
        const image = new Image()
        image.src = sampleURL(member,'cover')
        image.alt = member.label+' 封面'
        image.loading = 'lazy'
        const pages = document.createElement('small')
        const info = document.createElement('span')
        pages.textContent = '2027 · '+member.pdf.total+' 页'
        info.append(member.label.replace(/^2027年/,''),pages)
        const action = document.createElement('span')
        action.className = 'preview-action'
        action.textContent = '查看预览 →'
        card.append(image,info,action)
        grid.append(card)
      }
      section.append(grid)
      list.append(section)
    }
  }
  document.dispatchEvent(new Event('library:interactions'))
}
filter.oninput = refresh
return () => {
  if (!detail && $('#sort').value === 'count') return refresh()
  const counts = new Map(items.map(row => [row.parent || row.id,row.count]))
  for (const node of document.querySelectorAll('[data-download-count]')) {
    node.textContent = (node.textContent.startsWith('整包') ? '整包 · ' : '') + format(counts.get(node.dataset.downloadCount))+' 次下载'
  }
}
}

function sampleURL(row, page) {
  return '../../samples/'+row.pdf.key+'/'+page+'.webp'
}

function reader(row) {
  const pdf = row.pdf
  const area = document.createElement('section')
  area.className = 'reader'
  area.innerHTML = '<div class="heading"><h2>正文预览</h2><button>换一组 ↻</button></div><p></p><div class="leaves"></div>'
  const redraw = area.querySelector('button')
  redraw.hidden = pdf.pages.length <= 10
  let previous = ''
  function shuffle() {
    const pool = [...pdf.pages]
    for (let i=pool.length-1; i>0; i--) {
      const j = Math.floor(Math.random()*(i+1))
      ;[pool[i],pool[j]] = [pool[j],pool[i]]
    }
    const pages = pool.slice(0,10).sort((a,b)=>a-b)
    if (pages.join() === previous && pool.length>10) {
      pages[0] = pool[10]
      pages.sort((a,b)=>a-b)
    }
    previous = pages.join()
    area.querySelector('p').textContent = (pool.length>10 ? '随机选取 10 页' : '共 '+pages.length+' 页可预览')+' · 点击原页可放大'
    const leaves = area.querySelector('.leaves')
    leaves.replaceChildren()
    for (const page of pages) {
      const a = document.createElement('a')
      a.href = sampleURL(row,page)
      a.onclick = event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey) return
        event.preventDefault()
        library.viewer(row,pages,pages.indexOf(page))
      }
      const image = new Image()
      image.src = a.href
      image.alt = row.label+' 第 '+page+' 页'
      image.loading = 'lazy'
      a.append(image,'第 '+page+' 页')
      leaves.append(a)
    }
  }
  redraw.onclick = shuffle
  shuffle()
  return area
}
