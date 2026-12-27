// Browsers use the same JS on all official pages. No network is used by these DOM regressions.
const {test}=require('node:test'),assert=require('node:assert/strict')
const {readFileSync}=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom')
const js=name=>readFileSync(path.join(__dirname,'../scripts/library',name+'.js'),'utf8')
const flush=()=>new Promise(r=>setTimeout(r,0))
const slot='math1.questions'
const panel='<section id="resource-comments" data-slot="'+slot+'" aria-labelledby="resource-comments-heading"><h2 class="ri-panel-heading" id="resource-comments-heading">资料评论</h2><div data-ri-comments></div></section>'
const toolbar=(id=slot)=>'<span data-interaction-slot="'+id+'"></span>'
const result=(n=0,liked=false,comments=0)=>({likes:n,comments,liked})
function setup(t,html,handler,url='http://127.0.0.1:8731/resources/math1.questions/',options={}) {
  const dom=new JSDOM(html,{url,runScripts:'outside-only',pretendToBeVisual:!!options.animations});t.after(()=>dom.window.close())
  const {window:w}=dom,calls=[]
  if(options.deferComments)w.IntersectionObserver=class {
    constructor(callback){this.callback=callback}
    observe(node){w.revealComments=()=>this.callback([{target:node,isIntersecting:true}])}
    disconnect(){w.revealComments=()=>{}}
  }
  if(options.animations) {
    w.matchMedia=()=>({matches:!!options.reduced})
    w.Element.prototype.animate=function(frames,timing){
      const animation={element:this,frames,timing,cancelled:false,finishListener:null}
      options.animations.push(animation)
      return {cancel(){animation.cancelled=true},addEventListener(type,listener){if(type==='finish')animation.finishListener=listener}}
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
test('always-visible threads lazily load near the viewport; visitors read and paginate without login',async t=>{
  const comment={id:'a',body:'<img onerror="bad()">',author:{login:'reader'},category:'correction',year:2026,version:{file:'annual.zip',digest:'a'.repeat(64)},createdAt:'2026-12-27T00:00:00Z',status:'published'}
  const {d,calls,w}=setup(t,toolbar()+panel,(u)=>{
    if(u.pathname.endsWith('/session'))return {authenticated:false,loginAvailable:true}
    if(u.pathname.includes('/comments/'))return {comments:[{...comment,id:u.searchParams.has('cursor')?'b':'a'}],nextCursor:u.searchParams.has('cursor')?null:'x'}
    return {items:{[slot]:result(0,false,2)}}
  },'http://127.0.0.1:8731/resources/math1.questions/',{deferComments:true})
  await flush();assert.equal(calls.length,1)
  assert.equal(d.getElementById('resource-comments').tagName,'SECTION');assert.equal(d.querySelector('#resource-comments>summary'),null)
  w.revealComments();await flush();await flush()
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

test('instant optimistic like burst only animates the clicked heart; acknowledgements never replay it and failure rolls back',async t=>{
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
  button.click();button.click();buttons[1].click();await flush()
  assert.equal(calls.filter(c=>c[1].method==='PUT').length,1)
  assert.equal(animations.length,10,'Feedback begins before acknowledgement')
  assert.equal(button.textContent,'♥ 9')
  assert.equal(buttons[1].textContent,'♥ 9')
  assert.equal(button.getAttribute('aria-busy'),'true')
  assert.ok(button.disabled)
  assert.ok(button.querySelector('.ri-burst'))
  complete();await flush()
  assert.equal(animations.length,10,'Acknowledgement does not replay the burst')
  assert.equal(button.textContent,'♥ 10')
  assert.equal(buttons[1].textContent,'♥ 10')
  const burst=button.querySelector('.ri-burst'),particles=Array.from(burst.querySelectorAll('.ri-particle'))
  assert.equal(particles.length,8);assert.equal(burst.getAttribute('aria-hidden'),'true')
  assert.equal(buttons[1].querySelector('.ri-burst'),null)
  assert.equal(animations.length,10)
  assert.equal(animations[0].element,button.querySelector('.ri-like-heart'))
  assert.equal(animations[1].element,button.querySelector('.ri-like-count'))
  assert.ok(animations[0].frames.some(f=>/scale\(1\.3[5-9]/.test(f.transform)))
  assert.equal(animations[0].timing.duration,430)
  assert.equal(animations[1].timing.duration,320)
  assert.ok(animations.slice(2).every(a=>particles.includes(a.element)))
  assert.deepEqual(new Set(particles.map(x=>x.dataset.shape)),new Set(['ray','dot']))
  // When a short-duration ray finishes before another particle, the underlying
  // CSS cannot flash a colored bar at the original heart position.
  assert.ok(particles.every(p=>p.style.opacity==='0'))
  assert.ok(animations.slice(2).every(a=>a.timing.fill==='forwards'&&a.frames.at(-1).opacity===0))
  assert.ok(animations.slice(2).every(a=>typeof a.finishListener==='function'))
  const firstParticle=animations[2].element
  animations[2].finishListener()
  assert.equal(firstParticle.isConnected,false)
  assert.equal(burst.querySelectorAll('.ri-particle').length,7)
  // Clicking a different toolbar for the same slot stops the first burst immediately.
  buttons[1].click();assert.equal(button.querySelector('.ri-burst'),null)
  assert.ok(animations.slice(0,10).every(a=>a.cancelled))
  assert.equal(animations.length,12);assert.equal(buttons[1].textContent,'♡ 10')
  await flush();complete();await flush()
  assert.equal(animations.length,12)
  assert.equal(animations[10].element,buttons[1].querySelector('.ri-like-heart'))
  assert.equal(animations[10].timing.duration,190)
  assert.equal(d.querySelector('.ri-burst'),null)
  assert.equal(button.textContent,'♡ 9')
  // A contradictory acknowledgement restores confirmed state and stops the initial animation.
  mode='unchanged';button.click();assert.equal(animations.length,22);assert.equal(button.textContent,'♥ 9')
  await flush();complete();await flush()
  assert.equal(animations.length,22);assert.equal(button.textContent,'♡ 9')
  assert.equal(button.querySelector('.ri-burst'),null);assert.ok(animations.slice(12,22).every(a=>a.cancelled))
  mode='fail';button.click();assert.equal(animations.length,32);assert.equal(button.textContent,'♥ 9')
  await flush();complete();await flush()
  assert.equal(animations.length,32);assert.equal(button.textContent,'♡ 9')
  assert.equal(button.querySelector('.ri-burst'),null);assert.ok(animations.slice(22).every(a=>a.cancelled))
  assert.ok(button.disabled);assert.match(button.parentElement.textContent,/暂不可用/)
  button.parentElement.querySelector('.ri-error').click();await flush()
  assert.equal(button.disabled,false);assert.equal(button.textContent,'♡ 9');assert.equal(animations.length,32)
})

test('burst cleans itself and navigation while awaiting the server cancels it without any replay',async t=>{
  const animations=[],state={liked:false,n:0}
  let complete
  const {d,w}=setup(t,toolbar(),(u,o,b)=>{
    if(o.method==='PUT')return new Promise(resolve=>{complete=()=>{state.liked=b.liked;state.n=b.liked?1:0;resolve(result(state.n,state.liked))}})
    return {items:{[slot]:result(state.n,state.liked)}}
  },'http://127.0.0.1:8731/resources/math1.questions/',{animations})
  await flush();const button=d.querySelector('[data-ri-like]')
  button.click();await flush();complete();await flush()
  assert.equal(button.querySelectorAll('.ri-particle').length,8)
  await new Promise(r=>setTimeout(r,650))
  assert.equal(button.querySelector('.ri-burst'),null)
  button.click();await flush();complete();await flush()
  const before=animations.length
  button.click();await flush();assert.equal(animations.length,before+10)
  w.dispatchEvent(new w.Event('pagehide'));complete();await flush()
  assert.equal(animations.length,before+10)
  assert.ok(animations.slice(before).every(a=>a.cancelled))
  assert.equal(button.querySelector('.ri-burst'),null)
})

test('reduced motion updates the intent immediately, keeps the confirmed count, and never animates',async t=>{
  const animations=[]
  const {d}=setup(t,toolbar(),(u,o,b)=>o.method==='PUT'?result(b.liked?1:0,b.liked):{items:{[slot]:result()}},
    'http://127.0.0.1:8731/resources/math1.questions/',{animations,reduced:true})
  await flush();const b=d.querySelector('[data-ri-like]')
  b.click();assert.equal(b.textContent,'♥ 0');assert.equal(b.getAttribute('aria-busy'),'true')
  await flush();assert.equal(b.textContent,'♥ 1');assert.equal(b.getAttribute('aria-pressed'),'true')
  b.click();assert.equal(b.textContent,'♡ 1')
  await flush();assert.equal(b.textContent,'♡ 0');assert.deepEqual(animations,[])
})

test('only verified numeric GitHub identity supplies remote avatar; link and avatar host are fixed, error falls back without losing the comment',async t=>{
  const rows=[
    {id:'a',author:{id:'114509813',login:'CHNragdoll',isOwner:true,avatar_url:'https://other.test/evil.svg'}},
    {id:'b',author:{id:'../../malicious',login:'http://other.test'}},
    {id:'c',author:{id:'555',login:'another/other'}},
    {id:'d',author:null,status:'deleted',body:''},
  ].map(c=>({status:'published',body:'可读',createdAt:'2026-12-27T00:00:00Z',...c}))
  const {w,d}=setup(t,toolbar()+panel,u=>{
    if(u.pathname.endsWith('/session'))return {authenticated:false,loginAvailable:true}
    if(u.pathname.includes('/comments/'))return {comments:rows,total:rows.length}
    return {items:{[slot]:result(0,false,rows.length)}}
  },'https://kaoyan.dad.ac.cn/resources/math1.questions/#resource-comments')
  await flush()
  const first=d.querySelector('[data-ri-comment-id="a"]'),bad=d.querySelector('[data-ri-comment-id="b"]'),invalidLogin=d.querySelector('[data-ri-comment-id="c"]')
  const image=first.querySelector('.ri-avatar img'),profile=first.querySelector('a.ri-author-name'),avatar=first.querySelector('a.ri-avatar')
  assert.equal(image.src,'https://avatars.githubusercontent.com/u/114509813?s=80')
  assert.equal(image.referrerPolicy,'no-referrer')
  assert.equal(profile.href,'https://github.com/CHNragdoll')
  assert.equal(profile.rel,'noopener noreferrer')
  assert.equal(avatar.href,profile.href)
  assert.equal(avatar.target,'_blank');assert.equal(avatar.rel,'noopener noreferrer')
  assert.equal(avatar.getAttribute('aria-label'),'在 GitHub 查看 CHNragdoll 的主页')
  assert.equal(avatar.getAttribute('aria-hidden'),null)
  assert.match(first.textContent,/维护者/)
  assert.ok(!bad.querySelector('img'));assert.ok(!bad.querySelector('a.ri-author-name'))
  assert.ok(!invalidLogin.querySelector('a.ri-author-name,a.ri-avatar'))
  assert.ok(!bad.querySelector('a.ri-avatar'))
  assert.ok(!d.querySelector('[data-ri-comment-id="d"] a.ri-avatar,[data-ri-comment-id="d"] a.ri-author-name'))
  assert.ok(!d.body.innerHTML.includes('evil.svg'))
  image.dispatchEvent(new w.Event('error'));assert.ok(!first.querySelector('img'));assert.equal(first.querySelector('.ri-avatar').textContent,'C')
  assert.equal(first.querySelector('a.ri-avatar').href,profile.href)
  avatar.focus();assert.equal(d.activeElement,avatar)
  assert.equal(first.querySelector('.ri-comment-text').textContent,'可读')
})
test('loopback synthetic identities use distinct initials and no avatar fetch or profile link',async t=>{
  const rows=[{id:'a',author:{id:'test-reader1',login:'local-reader1'}},{id:'b',author:{id:'test-reader2',login:'local-reader2'}}]
    .map(c=>({...c,status:'published',body:'本机测试',createdAt:'2026-12-27T00:00:00Z'}))
  const {d,calls}=setup(t,toolbar()+panel,u=>{
    if(u.pathname.endsWith('/session'))return {authenticated:false,loginAvailable:false,testAuthEnabled:true}
    if(u.pathname.includes('/comments/'))return {comments:rows,total:rows.length}
    return {items:{[slot]:result(0,false,rows.length)}}
  },'http://127.0.0.1:8731/resources/math1.questions/#resource-comments')
  await flush()
  assert.deepEqual([...d.querySelectorAll('.ri-comment .ri-avatar')].map(e=>e.textContent),['R1','R2'])
  assert.equal(d.querySelectorAll('.ri-comment img,.ri-comment a.ri-author-name,.ri-comment a.ri-avatar').length,0)
  assert.equal(d.querySelectorAll('.ri-test-badge').length,2);assert.ok(calls.every(c=>c[0].hostname==='127.0.0.1'))
})

test('comment control matches the heart with an outline icon and count, no visual separator, and a keyboard-operable detail link',async t=>{
  const {d,w}=setup(t,toolbar()+panel,u=>{
    if(u.pathname.endsWith('/session'))return {authenticated:false}
    if(u.pathname.includes('/comments/'))return {comments:[],total:0}
    return {items:{[slot]:result(7,false,12)}}
  },'http://127.0.0.1:8731/resources/math1.questions/',{deferComments:true})
  await flush()
  const container=d.querySelector('[data-interaction-slot]'),thread=container.querySelector('[data-ri-thread]')
  assert.equal(container.querySelector('.ri-sep'),null);assert.equal(thread.tagName,'A')
  assert.ok(thread.querySelector('svg.ri-thread-icon > path'));assert.equal(thread.querySelector('svg').getAttribute('aria-hidden'),'true')
  assert.equal(thread.querySelector('.ri-thread-count').textContent,'12');assert.equal(thread.textContent.trim(),'12')
  assert.equal(thread.getAttribute('aria-label'),'查看这份资料的评论，12 条');assert.ok(thread.title.includes('评论'))
  assert.equal(thread.getAttribute('href'),'#resource-comments')
  thread.focus();assert.equal(d.activeElement,thread);thread.click()
  await flush();await flush();await flush()
  assert.equal(w.location.hash,'#resource-comments')
  assert.equal(d.getElementById('resource-comments').tagName,'SECTION')
  assert.equal(d.querySelector('#resource-comments>summary'),null)
  assert.ok(d.querySelector('.ri-list .ri-empty'))
})
test('comment count uses a dash, not a false zero, during an unavailable summary', async t=>{
  const {d}=setup(t,toolbar(),()=>({error:'unavailable'}))
  await flush();const thread=d.querySelector('[data-ri-thread]')
  assert.equal(thread.querySelector('.ri-thread-count').textContent,'—')
  assert.match(thread.getAttribute('aria-label'),/数量暂不可用/)
})

test('slow network: click animates instantly while the confirmed count waits for a one-second response',async t=>{
  const animations=[];let complete
  const {d,calls}=setup(t,toolbar(),(u,o,b)=>{
    if(o.method==='PUT')return new Promise(resolve=>{complete=()=>resolve(result(10,b.liked))})
    return {items:{[slot]:result(9)}}
  },'http://127.0.0.1:8731/resources/math1.questions/',{animations})
  await flush();const b=d.querySelector('[data-ri-like]')
  const start=performance.now()
  b.click()
  const immediate={ms:performance.now()-start,heart:b.querySelector('.ri-like-heart').textContent,count:b.querySelector('.ri-like-count').textContent,animations:animations.length,busy:b.getAttribute('aria-busy')}
  b.click()
  await new Promise(r=>setTimeout(r,1000))
  const pending={count:b.querySelector('.ri-like-count').textContent,animations:animations.length,disabled:b.disabled}
  complete();await flush()
  const confirmed={count:b.querySelector('.ri-like-count').textContent,heart:b.querySelector('.ri-like-heart').textContent,animations:animations.length,busy:b.getAttribute('aria-busy')}
  assert.ok(immediate.ms<100,'Local feedback should not wait for the HTTP response')
  assert.equal(immediate.heart,'♥');assert.equal(immediate.count,'9')
  assert.ok(immediate.animations>=9,'Heart and particle animations must begin synchronously')
  assert.equal(immediate.busy,'true')
  assert.equal(pending.count,'9');assert.ok(pending.disabled)
  assert.equal(calls.filter(c=>c[1].method==='PUT').length,1)
  assert.equal(confirmed.count,'10');assert.equal(confirmed.heart,'♥')
  assert.equal(confirmed.animations,immediate.animations,'Server acknowledgement must not replay the effect')
  assert.notEqual(confirmed.busy,'true')
})


test('a stale summary started mid-mutation cannot undo the later confirmed like',async t=>{
  let read=0,resolveOld,resolvePut
  const animations=[]
  const {w,d}=setup(t,toolbar(),(u,o,b)=>{
    if(o.method==='PUT')return new Promise(r=>{resolvePut=()=>r(result(10,b.liked))})
    if(++read===1)return {items:{[slot]:result(9)}}
    return new Promise(r=>{resolveOld=()=>r({items:{[slot]:result(9)}})})
  },'http://127.0.0.1:8731/resources/math1.questions/',{animations})
  await flush();const b=d.querySelector('[data-ri-like]')
  b.click();await flush()
  const refresh=w.ResourceInteractions.refresh(slot);await flush()
  resolvePut();await flush();assert.equal(b.textContent,'♥ 10')
  resolveOld();await refresh;assert.equal(b.textContent,'♥ 10')
  assert.equal(animations.length,10);assert.equal(b.disabled,false)
})

test('voter-cookie renewal retries the same intent without replaying the visual feedback',async t=>{
  let writes=0,reads=0,complete
  const animations=[]
  const {d}=setup(t,toolbar(),(u,o,b)=>{
    if(o.method==='PUT'){
      if(++writes===1)return {error:'voter_required'}
      return new Promise(r=>{complete=()=>r(result(10,b.liked))})
    }
    reads++;return {items:{[slot]:result(9)}}
  },'http://127.0.0.1:8731/resources/math1.questions/',{animations})
  await flush();const b=d.querySelector('[data-ri-like]')
  b.click();assert.equal(b.textContent,'♥ 9');assert.equal(animations.length,10)
  await flush()
  assert.equal(reads,2);assert.equal(writes,2);assert.equal(b.textContent,'♥ 9')
  complete();await flush()
  assert.equal(b.textContent,'♥ 10');assert.equal(animations.length,10)
})
