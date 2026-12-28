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
  const dom = new JSDOM('<body><a class="book-cover" href="#preview"><img></a><a class="zip-icon" href="#zip"></a><span class="deck-icon">art</span><div class="trial"><button disabled>test</button></div></body>', {runScripts:'outside-only'})
  t.after(() => dom.window.close())
  const w = dom.window, d = w.document
  w.eval('(' + touchSource.trim() + ')')()
  const send = (el, type, props = {}) => {
    const e = new w.PointerEvent(type,{bubbles:true,cancelable:true,pointerType:'touch',pointerId:1,isPrimary:true,clientX:10,clientY:30,button:0,...props})
    assert.ok(el.dispatchEvent(e), 'visual feedback must not prevent native gestures or clicks')
  }
  return {w,d,send,a:d.querySelector('a'),img:d.querySelector('img'),pressed:() => d.querySelector('[data-touch-pressed]')}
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

test('view changes animate only deliberate mouse/keyboard input with a fine pointer and never on unrelated modality changes', t => {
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
  assert.equal(container.dataset.viewMotion,undefined)
  delete root.dataset.motionInput
  assert.equal(container.dataset.viewMotion,undefined)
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
  assert.equal(container.dataset.viewMotion,undefined)
})
