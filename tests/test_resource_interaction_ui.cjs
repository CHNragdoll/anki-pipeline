// Browsers use the same JS on all official pages. No network is used by these DOM regressions.
const {test}=require('node:test'),assert=require('node:assert/strict')
const {readFileSync}=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom')
const js=name=>readFileSync(path.join(__dirname,'../scripts/library',name+'.js'),'utf8')
const flush=()=>new Promise(r=>setTimeout(r,0))
const slot='math1.questions'
const panel='<details id="resource-comments" data-slot="'+slot+'"><summary>资料评论</summary><div data-ri-comments></div></details>'
const toolbar=(id=slot)=>'<span data-interaction-slot="'+id+'"></span>'
const result=(n=0,liked=false,comments=0)=>({likes:n,comments,liked})
function setup(t,html,handler,url='http://127.0.0.1:8731/resources/math1.questions/',options={}) {
  const dom=new JSDOM(html,{url,runScripts:'outside-only'});t.after(()=>dom.window.close())
  const {window:w}=dom,calls=[]
  if(options.animations) {
    w.matchMedia=()=>({matches:!!options.reduced})
    w.Element.prototype.animate=function(frames,timing){
      options.animations.push({element:this,frames,timing})
      return {cancel(){}}
    }
  }
  w.fetch=async function(url,options) {
    const u=new URL(url),body=options.body?JSON.parse(options.body):null
    calls.push([u,options,body]);const response=await handler(u,options,body)
    return {ok:!response?.error,json:async()=>response}
  }
  w.eval(js('interactions'));if(html.includes('data-ri-comments'))w.eval(js('interaction-comments'))
  return {dom,w,d:w.document,calls}
}
test('batch unique slot IDs, anonymous set/unset, and preserve download anchors',async t=>{
  const ids=Array.from({length:81},(_,i)=>'exam.'+i),html='<a href="/original.pdf" data-interaction-download="'+slot+'">下载</a><hr>'+toolbar()+ids.map(x=>toolbar(x)).join('')
  const state={count:9,liked:false}
  const {w,d,calls}=setup(t,html,(url,opts,body)=>{
    if(opts.method==='PUT'){state.count+=body.liked===state.liked?0:body.liked?1:-1;state.liked=body.liked;return result(state.count,state.liked)}
    return {items:Object.fromEntries(url.searchParams.get('ids').split(',').map(x=>[x,result(state.count,state.liked)]))}
  })
  await flush()
  assert.deepEqual(calls.map(c=>c[0].searchParams.get('ids').split(',').length),[80,2])
  const boxes=d.querySelectorAll('[data-interaction-slot="'+slot+'"]'),button=boxes[0].querySelector('button')
  assert.equal(boxes.length,2);assert.equal(button.disabled,false);button.click();button.click();await flush()
  assert.equal(calls.filter(c=>c[1].method==='PUT').length,1)
  boxes.forEach(b=>assert.match(b.textContent,/♥ 10/));button.click();await flush()
  boxes.forEach(b=>assert.match(b.textContent,/♡ 9/))
  d.dispatchEvent(new w.Event('library:interactions'));assert.equal(calls.length,4)
  const original=d.querySelector('a[data-interaction-download]');assert.equal(original.getAttribute('href'),'/original.pdf');assert.equal(original.children.length,0)
})
test('failure is unknown, not zero; explicit retry recovers and exact download is intact',async t=>{
  let offline=true
  const {d}=setup(t,'<a href="https://github.com/example/releases/download/v1/notes.pdf" data-interaction-download="'+slot+'">下载</a>',()=>{
    if(offline)throw Error('offline');return {items:{[slot]:result(0)}}
  })
  await flush();const box=d.querySelector('[data-interaction-slot]'),original=d.querySelector('a')
  assert.match(box.textContent,/暂不可用/);assert.match(box.querySelector('.ri-like').textContent,/—/);assert.ok(box.querySelector('.ri-like').disabled)
  assert.equal(original.href,'https://github.com/example/releases/download/v1/notes.pdf')
  offline=false;box.querySelector('.ri-error').click();await flush();assert.equal(box.querySelector('.ri-error').hidden,true);assert.equal(box.querySelector('.ri-like').disabled,false)
})
test('Pages mirror reads canonical without credentials and writes link to matching new site path',async t=>{
  const {d,calls}=setup(t,toolbar(),()=>({items:{[slot]:result(3)}}),'https://chnragdoll.github.io/anki-pipeline/catalog/all/?q=301')
  await flush();assert.equal(calls.length,1);assert.equal(calls[0][1].credentials,'omit');assert.equal(calls[0][0].origin,'https://kaoyan.dad.ac.cn')
  assert.equal(d.querySelector('[data-ri-like]').href,'https://kaoyan.dad.ac.cn/catalog/all/?q=301')
  assert.equal(d.querySelector('[data-ri-thread]').href,'https://chnragdoll.github.io/anki-pipeline/resources/math1.questions/#resource-comments')
})
test('collapsed threads are lazy; signed-out visitors can read text, paginate and see version without login',async t=>{
  const comment={id:'a',body:'<img onerror="bad()">',author:{login:'reader'},category:'correction',year:2026,version:{file:'annual.zip',digest:'a'.repeat(64)},createdAt:'2026-12-27T00:00:00Z',status:'published'}
  const {d,calls}=setup(t,toolbar()+panel,(u)=>{
    if(u.pathname.endsWith('/session'))return {authenticated:false,loginAvailable:true}
    if(u.pathname.includes('/comments/'))return {comments:[{...comment,id:u.searchParams.has('cursor')?'b':'a'}],nextCursor:u.searchParams.has('cursor')?null:'x'}
    return {items:{[slot]:result(0,false,2)}}
  })
  await flush();assert.equal(calls.length,1)
  d.querySelector('details').open=true;await flush();await flush()
  assert.equal(d.querySelector('article img'),null);assert.match(d.querySelector('article').textContent,/SHA-256 aaaaaaaaaaaa/);assert.match(d.querySelector('article').textContent,/<img onerror=/)
  assert.match(d.querySelector('.ri-login').href,/auth\/login/);assert.equal(d.querySelector('[name=body]'),null)
  d.querySelector('[data-ri-next]').click();await flush();assert.equal(d.querySelectorAll('article').length,2)
})
test('test identity only when explicitly enabled on loopback; authenticated comment writes have CSRF and version is assigned server-side',async t=>{
  let auth=false,posted=null
  const {d,calls,w}=setup(t,toolbar()+panel,(u,o,b)=>{
    if(u.pathname.endsWith('/session'))return {authenticated:auth,user:auth?{login:'local-reader1'}:null,csrfToken:auth?'local-csrf':null,testAuthEnabled:true}
    if(u.pathname.endsWith('test-login')){auth=true;return {}}
    if(u.pathname.includes('/comments/')){if(o.method==='POST')posted=[o,b];return {comments:[],nextCursor:null}}
    return {items:{[slot]:result(0,false,0)}}
  },'http://127.0.0.1:8731/resources/math1.questions/#resource-comments')
  await flush();d.querySelector('[data-ri-local-identity="reader1"]').click();await flush()
  const f=d.querySelector('.ri-compose');f.elements.body.value='第 17 题已核对';f.elements.question.value='17';f.elements.year.value='2026'
  f.dispatchEvent(new w.Event('submit',{cancelable:true}));await flush()
  assert.equal(posted[1].year,2026);assert.equal(posted[1].question,'17');assert.equal(posted[1].version,undefined)
  assert.equal(posted[0].headers['X-CSRF-Token'],'local-csrf')
  assert.ok(calls.every(c=>c[0].hostname==='127.0.0.1'))
})

test('only confirmed local state changes animate the clicked heart and count; failure, a busy click and unchanged reply do not',async t=>{
  const animations=[],state={n:9,liked:false}
  let complete,mode='normal'
  const {d,calls}=setup(t,toolbar()+toolbar(),(u,o,b)=>{
    if(o.method==='PUT')return new Promise(resolve=>{
      complete=()=>{
        if(mode==='fail')return resolve({error:'unavailable'})
        if(mode!=='unchanged'&&b.liked!==state.liked){state.n+=b.liked?1:-1;state.liked=b.liked}
        resolve(result(state.n,state.liked))
      }
    })
    return {items:{[slot]:result(state.n,state.liked)}}
  },'http://127.0.0.1:8731/resources/math1.questions/',{animations})
  await flush()
  const buttons=Array.from(d.querySelectorAll('[data-ri-like]')),button=buttons[0]
  assert.equal(animations.length,0)
  button.click();button.click();await flush()
  assert.equal(calls.filter(c=>c[1].method==='PUT').length,1)
  assert.equal(animations.length,0,'No optimistic animation while awaiting the server')
  complete();await flush();assert.equal(animations.length,2)
  assert.equal(button.textContent,'♥ 10')
  assert.equal(buttons[1].textContent,'♥ 10')
  assert.equal(animations[0].element,button.querySelector('.ri-like-heart'))
  assert.equal(animations[1].element,button.querySelector('.ri-like-count'))
  assert.equal(animations[0].timing.duration,300)
  assert.equal(animations[1].timing.duration,240)
  button.click();await flush();complete();await flush()
  assert.equal(animations.length,4)
  assert.equal(animations[2].timing.duration,190)
  assert.equal(button.textContent,'♡ 9')
  // An idempotent/unchanged acknowledgement never replays a successful animation.
  mode='unchanged';button.click();await flush();complete();await flush()
  assert.equal(animations.length,4);assert.equal(button.textContent,'♡ 9')
  mode='fail';button.click();await flush();complete();await flush()
  assert.equal(animations.length,4);assert.equal(button.textContent,'♡ 9')
  assert.ok(button.disabled);assert.match(button.parentElement.textContent,/暂不可用/)
})
test('reduced motion updates confirmed state and count without animating either',async t=>{
  const animations=[]
  const {d}=setup(t,toolbar(),(u,o,b)=>o.method==='PUT'?result(b.liked?1:0,b.liked):{items:{[slot]:result()}},
    'http://127.0.0.1:8731/resources/math1.questions/',{animations,reduced:true})
  await flush();const b=d.querySelector('[data-ri-like]')
  b.click();await flush();assert.equal(b.textContent,'♥ 1');assert.equal(b.getAttribute('aria-pressed'),'true')
  b.click();await flush();assert.equal(b.textContent,'♡ 0');assert.deepEqual(animations,[])
})
