const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {JSDOM} = require('jsdom')

const home = fs.readFileSync(path.join(__dirname,'../scripts/library/home.js'), 'utf8')
// Use the production function without booting the full catalog or hitting its feeds.
const source = home.slice(home.indexOf('function animateZip('), home.indexOf('function quickFilters('))
const fixture = '<div class="zip-row"><a href="#zip">ZIP</a><button>详情</button><svg><g class="teeth"></g><g class="pull"></g><g class="handle"></g><path class="rail"/><path class="rail"/><path class="opening"/></svg></div>'
function harness(t) {
  const dom = new JSDOM('<body></body>', {runScripts:'outside-only'})
  t.after(() => dom.window.close())
  const w = dom.window, d = w.document
  let now = 0, issued = 0, registrations = 0
  const frames = new Map()
  const reduced = new w.EventTarget()
  reduced.matches = false
  const on = reduced.addEventListener.bind(reduced)
  reduced.addEventListener = (...args) => { ++registrations; on(...args) }
  w.matchMedia = q => q.includes('reduced-motion') ? reduced : {matches:false}
  w.requestAnimationFrame = cb => { frames.set(++issued,cb); return issued }
  w.cancelAnimationFrame = id => frames.delete(id)
  Object.defineProperty(w.performance, 'now', {value:() => now})
  const animate = w.eval('(' + source.trim() + ')')
  function make() {
    d.body.insertAdjacentHTML('beforeend', fixture)
    const row = d.body.lastElementChild, a = row.querySelector('a'), b = row.querySelector('button')
    animate(row, row.querySelector('svg'))
    return {
      row, a, b,
      y: () => Number(row.querySelector('.pull').getAttribute('transform').match(/ ([\d.]+)\)/)[1]),
      pointer: (type, pointerType) => row.dispatchEvent(new w.PointerEvent(type,{pointerType})),
      // jsdom has no keyboard vs touch focus modality. The browser integration
      // uses actual keyboard and touchscreen input; here explicitly set the UA result.
      enter: (el, visible) => { el.matches = q => q === ':focus-visible' && visible; el.dispatchEvent(new w.FocusEvent('focusin',{bubbles:true})) },
      leave: (el,next) => el.dispatchEvent(new w.FocusEvent('focusout',{bubbles:true,relatedTarget:next}))
    }
  }
  return {
    make,
    pending:() => frames.size, issued:() => issued, registrations:() => registrations,
    tick(dt) { now += dt; const active = [...frames.entries()]; for (const [id,cb] of active) if (frames.delete(id)) cb(now) },
    reduce(value) {
      reduced.matches = value
      const ev = new w.Event('change')
      Object.defineProperty(ev,'matches',{value}); reduced.dispatchEvent(ev)
    }
  }
}

test('touch/pen drag and touch focus leave the ZIP still and schedule no frames', t => {
  const env = harness(t), r = env.make()
  for (const pointer of ['touch','pen']) {
    r.pointer('pointerenter',pointer); r.pointer('pointerdown',pointer); r.enter(r.a,false)
    for (const dt of [90,245,100]) { env.tick(dt); assert.equal(r.y(),8) }
    r.pointer('pointercancel',pointer); r.pointer('pointerleave',pointer); r.leave(r.a,null)
  }
  assert.equal(env.issued(),0)
})
test('physical mouse opens in 430 ms and closes in 340 ms without restarting on duplicate enter', t => {
  const env = harness(t), r = env.make()
  r.pointer('pointerenter','mouse'); env.tick(215); assert.equal(r.y(),19.5)
  const frames = env.issued()
  r.pointer('pointerenter','mouse'); assert.equal(env.issued(),frames)
  env.tick(215); assert.equal(r.y(),31); assert.equal(env.pending(),0)
  r.pointer('pointerleave','mouse'); env.tick(170); assert.equal(r.y(),19.5)
  env.tick(170); assert.equal(r.y(),8); assert.equal(env.pending(),0)
})
test('visible keyboard focus survives mouse leave and moving focus within the row', t => {
  const env = harness(t), r = env.make()
  r.enter(r.a,true); env.tick(430); assert.equal(r.y(),31)
  r.pointer('pointerenter','mouse'); r.pointer('pointerleave','mouse')
  r.leave(r.a,r.b); r.enter(r.b,true); assert.equal(env.pending(),0)
  r.leave(r.b,null); env.tick(340); assert.equal(r.y(),8)
  r.enter(r.a,false); assert.equal(env.pending(),0)
})
test('reversal, pointer cancellation and a detached row settle with no queued work', t => {
  const env = harness(t), r = env.make()
  r.pointer('pointerenter','mouse'); env.tick(120)
  const open = r.y(); assert.ok(open > 8)
  r.pointer('pointerleave','mouse'); assert.equal(env.pending(),1)
  env.tick(60); assert.ok(r.y() < open)
  r.pointer('pointercancel','mouse'); assert.equal(r.y(),8); assert.equal(env.pending(),0)
  r.pointer('pointerenter','mouse'); env.tick(90); r.row.remove(); env.tick(16)
  assert.equal(env.pending(),0)
})
test('preference changes reset open and moving rows immediately; filter rebuilds do not multiply listeners', t => {
  const env = harness(t), r = env.make(), r2 = env.make()
  r.pointer('pointerenter','mouse'); env.tick(430)
  r2.enter(r2.a,true); env.tick(50)
  env.reduce(true); assert.equal(r.y(),8); assert.equal(r2.y(),8); assert.equal(env.pending(),0)
  r.enter(r.a,true); r.pointer('pointerenter','mouse'); env.tick(430); assert.equal(r.y(),8); assert.equal(env.pending(),0)
  r2.row.remove(); env.make()
  assert.equal(env.registrations(),1)
  env.reduce(false); r.pointer('pointerenter','mouse'); env.tick(430); assert.equal(r.y(),31)
})

const touchSource = home.slice(home.indexOf('function installTouchFeedback('), home.indexOf('function animateZip('))
function touches(t) {
  const dom = new JSDOM('<body><a class="book-cover" href="#preview"><img></a><a class="zip-icon" href="#zip"></a><span class="deck-icon">art</span><div class="trial"><button disabled>test</button></div></body>', {runScripts:'outside-only',url:'https://library.test/catalog/math/',pretendToBeVisual:true})
  t.after(() => dom.window.close())
  const w = dom.window, d = w.document
  const reduced = new w.EventTarget()
  reduced.matches = false; w.matchMedia = () => reduced
  const timers = new Map(); let clock = 0
  w.setTimeout = (fn,ms) => { timers.set(++clock,{fn,ms}); return clock }
  w.clearTimeout = id => timers.delete(id)
  const install = w.eval('(' + touchSource.trim() + ')'); install()
  const send = (el, type, props = {}) => {
    const e = new w.PointerEvent(type,{bubbles:true,cancelable:true,pointerType:'touch',pointerId:1,isPrimary:true,clientX:10,clientY:30,button:0,...props})
    assert.ok(el.dispatchEvent(e), 'visual feedback must not prevent native gestures or clicks')
  }
  const click = (el,props={}) => !el.dispatchEvent(new w.PointerEvent('click',{bubbles:true,cancelable:true,pointerType:'touch',detail:1,button:0,...props}))
  function tap(el,props={}) { send(el,'pointerdown'); send(el,'pointerup'); return click(el,props) }
  function finish() { for (const [id,{fn}] of [...timers]) if (timers.delete(id)) fn() }
  return {w,d,send,click,tap,finish,timers,install,reduced,a:d.querySelector('a'),img:d.querySelector('img'),pressed:() => d.querySelector('[data-touch-pressed]')}
}
test('delegated feedback is synchronous and scoped to the tapped actionable control only', t => {
  const {d,send,a,img,pressed} = touches(t)
  send(img,'pointerdown'); assert.equal(pressed(),a)
  send(img,'pointermove',{clientX:13,clientY:34}); assert.equal(pressed(),a)
  send(img,'pointerup'); assert.equal(pressed(),null)
  send(img,'pointerdown',{pointerType:'mouse'}); assert.equal(pressed(),null)
  send(d.querySelector('span'),'pointerdown'); assert.equal(pressed(),null)
  send(d.querySelector('button'),'pointerdown'); assert.equal(pressed(),null)
  for (const [outer, css] of [
    ['<a class="deck-icon" href="#a"></a>','a.deck-icon'],
    ['<div class="members"><a href="#a">member</a></div>','.members a'],
    ['<div class="viewer"><button>关闭</button></div>','.viewer button'],
    ['<div class="view-switch"><button>列表</button></div>','.view-switch button'],
    ['<a data-download-slot="math1.questions" href="#a">下载</a>','[data-download-slot]']
  ]) {
    d.body.insertAdjacentHTML('beforeend',outer)
    const el = d.querySelector(css)
    send(el,'pointerdown',{pointerType:'pen'}); assert.equal(pressed(),el)
    send(el,'pointerup',{pointerType:'pen'}); assert.equal(pressed(),null)
  }
})
test('pan, cancel, multi-touch, scroll, tab visibility, window blur and pagehide clear touch feedback', t => {
  const {d,w,send,a,img,pressed} = touches(t)
  const cancellations = [
    () => send(img,'pointermove',{clientX:19}),
    () => send(img,'pointercancel'),
    () => send(img,'pointerdown',{pointerId:2,isPrimary:false}),
    () => img.dispatchEvent(new w.Event('scroll')),
    () => d.dispatchEvent(new w.Event('visibilitychange')),
    () => w.dispatchEvent(new w.Event('blur')),
    () => w.dispatchEvent(new w.Event('pagehide'))
  ]
  for (const cancel of cancellations) {
    send(img,'pointerdown'); assert.equal(pressed(),a)
    send(img,'pointermove',{pointerId:2,clientY:60}); assert.equal(pressed(),a)
    cancel(); assert.equal(pressed(),null)
    send(img,'pointerup')
  }
})
test('hybrid touch suppression outlives release; a real mouse over or move restores hover immediately', t => {
  const {d,send,img} = touches(t), root = d.documentElement
  send(img,'pointerover'); send(img,'pointerdown'); send(img,'pointerup')
  assert.equal(root.dataset.motionInput,'touch')
  send(img,'pointermove',{pointerType:'mouse'}); assert.equal(root.dataset.motionInput,undefined)
  send(img,'pointerdown',{pointerType:'pen'}); send(img,'pointercancel',{pointerType:'pen'})
  assert.equal(root.dataset.motionInput,'touch')
  send(img,'pointerover',{pointerType:'mouse'}); assert.equal(root.dataset.motionInput,undefined)
})

test('view changes animate deliberate touch/mouse/keyboard input and never on unrelated modality changes', t => {
  const dom = new JSDOM('<body><template id="view-switch"><div class="view-switch"><button data-mode="list">列表</button><button data-mode="grid">网格</button></div></template><div id="bar"></div><section id="container"></section></body>', {runScripts:'outside-only',url:'https://library.test/catalog/'})
  t.after(() => dom.window.close())
  const w = dom.window,d = w.document,root=d.documentElement,bar=d.querySelector('#bar'),container=d.querySelector('#container')
  let fine=true,reduce=false,id=0
  const pending = new Map()
  w.matchMedia = query => ({matches:query.includes('reduced-motion') ? reduce : fine})
  w.setTimeout = cb => { pending.set(++id,cb); return id }
  w.clearTimeout = n => pending.delete(n)
  const viewSource = home.slice(home.indexOf('function viewSwitch('),home.indexOf('// Mobile browsers can delay'))
  w.eval('const $=s=>document.querySelector(s);' + viewSource + 'viewSwitch(document.querySelector("#container"),document.querySelector("#bar"),"catalogMode")')
  function click(mode,props={}) {
    bar.querySelector('[data-mode='+mode+']').dispatchEvent(new w.PointerEvent('click',{bubbles:true,pointerType:'mouse',detail:1,...props}))
    assert.equal(container.dataset.mode,mode)
  }
  assert.equal(container.dataset.viewMotion,undefined)
  root.dataset.motionInput='touch'
  click('grid',{pointerType:'touch'})
  assert.equal(container.dataset.viewMotion,'on')
  const touchTimer = [...pending.keys()][0]
  delete root.dataset.motionInput
  assert.equal(container.dataset.viewMotion,'on'); assert.deepEqual([...pending.keys()],[touchTimer])
  click('list')
  assert.equal(container.dataset.viewMotion,'on')
  click('grid')
  assert.equal(pending.size,1)
  click('grid')
  assert.equal(pending.size,1,'the current mode does not retrigger motion')
  for (const [timer,cb] of pending) { pending.delete(timer); cb() }
  assert.equal(container.dataset.viewMotion,undefined)
  root.dataset.motionInput='touch'
  click('list',{pointerType:'',detail:0})
  assert.equal(container.dataset.viewMotion,'on','keyboard is independent of last touch')
  reduce=true
  click('grid',{pointerType:'',detail:0})
  assert.equal(container.dataset.viewMotion,undefined); assert.equal(pending.size,0)
  fine=false;reduce=false
  click('list',{pointerType:'',detail:0})
  assert.equal(container.dataset.viewMotion,'on')
})

test('confirmed ZIP animation opens to exactly 31, holds and closes all the way to 8', t => {
  const env=harness(t), r=env.make()
  r.row.setAttribute('data-touch-motion',''); r.row.dispatchEvent(new r.row.ownerDocument.defaultView.Event('library:touch-motion'))
  env.tick(215); assert.equal(r.y(),19.5)
  env.tick(215); assert.equal(r.y(),31)
  env.tick(150); assert.equal(r.y(),31)
  r.row.removeAttribute('data-touch-motion'); r.row.dispatchEvent(new r.row.ownerDocument.defaultView.Event('library:touch-motion'))
  env.tick(170); assert.equal(r.y(),19.5)
  env.tick(170); assert.equal(r.y(),8); assert.equal(env.pending(),0)
})

test('other artwork touch taps stay visual only; featured taps and native links navigate',t=>{
  const {w,d,send,click,tap,timers,finish,reduced}=touches(t)
  d.body.insertAdjacentHTML('beforeend','<div class="resource-row zip-row"><a class="resource-link" href="/resources/annual2027.core/">title</a><a class="zip-icon" href="/resources/annual2027.core/"><svg></svg></a><a data-download-slot="annual2027.core" href="#download">download</a></div><div class="features"><a class="deck-row" href="/resources/redbook2027.anki/"><span class="title">title</span><span class="deck-icon">art</span></a></div>')
  const row=d.querySelector('.zip-row'), icon=row.querySelector('.zip-icon'), art=d.querySelector('.features .deck-icon'), start=w.location.href
  assert.equal(tap(row.querySelector('.resource-link')),false); assert.equal(timers.size,0)
  assert.equal(tap(row.querySelector('[data-download-slot]')),false); assert.equal(timers.size,0)
  assert.equal(tap(icon.querySelector('svg')),true); assert.ok(row.hasAttribute('data-touch-motion'))
  assert.equal([...timers.values()][0].ms,580)
  assert.equal(tap(icon),true,'a second actual tap replays, never navigates')
  assert.equal(timers.size,1); finish(); assert.equal(timers.size,0); assert.equal(w.location.href,start)
  send(art,'pointerdown'); send(art,'pointerup'); delete d.documentElement.dataset.motionInput
  assert.equal(click(art,{pointerType:'mouse'}),false,'compat click after confirmed touch still activates the featured link')
  assert.ok(art.parentElement.hasAttribute('data-touch-motion')); assert.equal([...timers.values()][0].ms,890)
  d.dispatchEvent(new w.Event('scroll')); assert.equal(timers.size,0); assert.equal(d.querySelector('[data-touch-motion]'),null)
  reduced.matches=true
  assert.equal(tap(icon),true,'reduced motion must not turn artwork into a navigation control'); assert.equal(timers.size,0)
  reduced.matches=false
  send(icon,'pointerdown'); send(icon,'pointermove',{clientX:50}); send(icon,'pointerup')
  assert.equal(click(icon),true); assert.equal(timers.size,0)
  send(icon,'pointerdown'); send(icon,'pointercancel'); send(icon,'pointerup')
  assert.equal(click(icon),true); assert.equal(timers.size,0)
  send(icon,'pointerdown'); send(icon,'pointerdown',{pointerId:2,isPrimary:false}); send(icon,'pointerup')
  assert.equal(click(icon),true); assert.equal(timers.size,0)
  assert.equal(click(icon,{detail:0,pointerType:''}),false); assert.equal(timers.size,0)
  assert.equal(tap(icon,{metaKey:true}),false,'modified clicks preserve the original link'); assert.equal(timers.size,0)
  send(icon,'pointerdown',{pointerType:'mouse'}); send(icon,'pointerup',{pointerType:'mouse'})
  assert.equal(click(icon,{pointerType:'mouse'}),false); assert.equal(timers.size,0)
  assert.equal(tap(d.querySelector('.features .title')),false); assert.equal(timers.size,1); assert.ok(art.hasAttribute('data-touch-motion')); finish()
})
test('PDF cover, member artwork and explicit icon buttons finish entirely in place; member text and actual sample pages remain immediate',t=>{
  const {w,d,send,click,tap,timers,finish,img,a}=touches(t)
  const start=w.location.href
  assert.equal(tap(img),true); assert.ok(a.hasAttribute('data-touch-motion'))
  assert.equal([...timers.values()][0].ms,270); finish()
  assert.equal(a.hasAttribute('data-touch-motion'),false); assert.equal(w.location.href,start)
  tap(img); w.dispatchEvent(new w.Event('blur')); finish(); assert.equal(a.hasAttribute('data-touch-motion'),false)
  d.body.insertAdjacentHTML('beforeend','<div class="members"><a href="/resources/annual2027.math1/"><img><span>title</span><span class="preview-action">查看预览</span></a></div><div class="reader"><div class="leaves"><a href="#sample"><img></a></div></div>')
  const member=d.querySelector('.members a')
  assert.equal(tap(member.querySelector('img')),true);assert.ok(member.hasAttribute('data-touch-motion'));finish()
  send(member.querySelector('img'),'pointerdown');send(member.querySelector('img'),'pointerup')
  delete d.documentElement.dataset.motionInput
  assert.equal(click(member,{pointerType:'mouse'}),true,'compat click retargeted to the member anchor is still art-only')
  assert.equal(d.documentElement.dataset.motionInput,'touch');finish()
  send(member.querySelector('img'),'pointerdown');send(member.querySelector('img'),'pointercancel')
  assert.equal(click(member,{pointerType:'touch'}),true,'canceled art-origin retargeted click neither navigates nor animates');assert.equal(timers.size,0)
  assert.equal(tap(member.querySelector('span')),false);assert.equal(tap(member.querySelector('.preview-action')),false)
  assert.equal(tap(d.querySelector('.leaves img')),false,'sample viewer remains the explicit action')
  d.body.insertAdjacentHTML('beforeend','<div class="zip-row"><button class="zip-icon" type="button">zip</button></div><div class="deck-row"><button class="deck-icon" type="button">anki</button></div>')
  for (const [selector,duration] of [['button.zip-icon',580],['button.deck-icon',890]]) {
    const b=d.querySelector(selector)
    assert.equal(tap(b),true)
    assert.ok(b.parentElement.hasAttribute('data-touch-motion'))
    assert.equal([...timers.values()][0].ms,duration); finish()
    assert.equal(b.parentElement.hasAttribute('data-touch-motion'),false)
    click(b,{detail:0,pointerType:''}); assert.ok(b.parentElement.hasAttribute('data-touch-motion')); finish()
  }
})
test('overflow-hidden featured card scroll does not cut short visual feedback; actual page scroll and wheel still cancel',t=>{
  const {w,d,tap,timers}=touches(t)
  d.body.insertAdjacentHTML('beforeend','<div class="features"><a href="/catalog/annual2027/"><img alt=""></a></div>')
  const card=d.querySelector('.features a'),image=card.querySelector('img')
  assert.equal(tap(image),false)
  assert.ok(image.hasAttribute('data-touch-motion'));assert.equal([...timers.values()][0].ms,270)
  card.dispatchEvent(new w.Event('scroll'))
  assert.ok(image.hasAttribute('data-touch-motion'));assert.equal(timers.size,1,'overflow-hidden card scroll notification is internal')
  d.dispatchEvent(new w.Event('scroll'))
  assert.equal(image.hasAttribute('data-touch-motion'),false);assert.equal(timers.size,0)
  assert.equal(tap(image),false)
  card.dispatchEvent(new w.WheelEvent('wheel',{bubbles:true,deltaY:30}))
  assert.equal(timers.size,0);assert.equal(image.hasAttribute('data-touch-motion'),false)
})

test('retargeting focus from one recommendation link to the next does not erase a confirmed tap',t=>{
  const {w,d,send,click,tap,finish,timers}=touches(t)
  d.body.insertAdjacentHTML('beforeend','<div class="features"><a href="/catalog/annual2027/"><img></a><a href="/catalog/notes/"><img></a></div>')
  const [first,second]=d.querySelectorAll('.features a')
  first.focus()
  assert.equal(tap(first.querySelector('img')),false);finish()
  const image=second.querySelector('img')
  send(image,'pointerdown');send(image,'pointerup')
  second.focus() // the old anchor's blur reaches the capturing window listener
  assert.equal(click(image),false)
  assert.ok(image.hasAttribute('data-touch-motion'));assert.equal(timers.size,1)
  w.dispatchEvent(new w.Event('blur'))
  assert.equal(image.hasAttribute('data-touch-motion'),false);assert.equal(timers.size,0)
})


test('every featured card region plays artwork and permits one immediate native link activation',t=>{
  const {d,send,click,tap,timers,finish,reduced,pressed}=touches(t)
  d.body.insertAdjacentHTML('beforeend','<div class="features"><a href="#pdf"><span><b>title</b><i>download</i></span><img></a><a class="deck-row" href="#anki"><span><b>title</b><i>study</i></span><span class="deck-icon"><svg><g></g></svg></span></a></div>')
  for (const card of d.querySelectorAll('.features a')) {
    const art=card.querySelector('img,.deck-icon')
    for (const target of [card,card.querySelector('b'),card.querySelector('i'),art,art.querySelector('g')].filter(Boolean)) {
      send(target,'pointerdown')
      assert.equal(pressed(),art,'the original artwork starts press feedback anywhere in the card')
      send(target,'pointerup')
      assert.equal(click(target),false,'no preventDefault or artificial navigation delay')
      assert.ok(art.hasAttribute('data-touch-motion'))
      finish()
    }
    send(art,'pointerdown');send(art,'pointerup')
    assert.equal(click(card,{pointerType:'mouse'}),false,'retargeted compatibility click is native')
    assert.ok(art.hasAttribute('data-touch-motion'));finish()
    send(card,'pointerdown');send(card,'pointermove',{clientX:30});send(card,'pointerup')
    assert.equal(pressed(),null);assert.equal(click(card),true,'canceled gesture cannot navigate')
    assert.equal(timers.size,0)
    reduced.matches=true
    assert.equal(tap(art),false,'reduced motion preserves navigation')
    assert.equal(timers.size,0)
    reduced.matches=false
  }
})
