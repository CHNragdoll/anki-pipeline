#!/usr/bin/env node
// Real browser, generated catalogue and local Worker/D1. Never opens an external asset.
// Optional INTERACTION_EVIDENCE_DIR receives local test screenshots and a manifest.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs/promises'),os=require('node:os'),path=require('node:path');
const {startPreview}=require('../scripts/interaction_preview.cjs');
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||'playwright-core');
(async()=>{
  const temp=await fs.mkdtemp(path.join(os.tmpdir(),'anki-interaction-e2e-'));
  const evidence=process.env.INTERACTION_EVIDENCE_DIR?path.resolve(process.env.INTERACTION_EVIDENCE_DIR):null;
  const checks=[],screens=[],external=[],errors=[],mutations=[],tracked=[],buttonContrast=[],likeMotion={},featuredLayouts=[],commentLayout=[],toolbarLayout=[];
  const math='math1.questions',zip='annual2027.core',member=zip+'-01';
  let browser,preview;
  const pass=name=>{checks.push(name);console.log('PASS '+name)};
  try{
    if(evidence)await fs.mkdir(evidence,{recursive:true});
    preview=await startPreview({state:temp,port:0});const origin=preview.origin;
    const runPort=Number(new URL(origin).port);
    const exe=process.env.CHROMIUM_PATH||(process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':undefined);
    browser=await chromium.launch({headless:true,executablePath:exe,args:['--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * 127.0.0.1']});
    async function context(options={}){
      const ctx=await browser.newContext({viewport:{width:1280,height:920},...options});
      await ctx.route('**/*',r=>{
        const u=new URL(r.request().url());
        if(u.origin!==origin){external.push(u.origin+u.pathname);return r.abort()}
        if(/^\/(api\/download-source|d\/)/.test(u.pathname)){tracked.push(u.pathname);return r.abort()}
        if(r.request().method()!=='GET'&&u.pathname.startsWith('/api/interactions/'))mutations.push(r.request().method()+' '+u.pathname);
        return r.continue();
      });
      // Observe native animations only; never fabricate a successful API call or a visual event.
      await ctx.addInitScript(()=>{
        const original=Element.prototype.animate;window.__observedInteractionMotion=[];window.__particleHandles=new WeakMap();window.__particleFinishes=[];window.__likeClicks=[];window.__likeClickAt=null;
        document.addEventListener('click',event=>{
          const btn=event.target?.closest?.('[data-ri-like]');
          if(btn){window.__likeClickAt=performance.now();window.__likeClicks.push({at:window.__likeClickAt,trusted:event.isTrusted})}
        },true);
        Element.prototype.animate=function(...args){
          const result=Reflect.apply(original,this,args);
          if(this.matches('.ri-particle')){
            window.__particleHandles.set(this,result);
            // Observer subscribes before business cleanup; read the actual computed opacity at native finish.
            result.addEventListener('finish',()=>{
              const st=getComputedStyle(this);
              window.__particleFinishes.push({shape:this.dataset.shape,opacity:Number(st.opacity),transform:st.transform,
                time:result.currentTime,duration:result.effect.getTiming().duration,connected:this.isConnected});
            },{once:true});
          }
          if(this.matches('.ri-like-heart,.ri-like-count,.ri-burst .ri-particle')){
            window.__observedInteractionMotion.push({part:this.className,keyframes:result.effect.getKeyframes().map(k=>k.transform).filter(Boolean),
              clickToStartMs:window.__likeClickAt===null?null:performance.now()-window.__likeClickAt,durationMs:result.effect.getTiming().duration,fill:result.effect.getTiming().fill,pressed:this.closest('[data-ri-like]')?.getAttribute('aria-pressed')});
          }
          return result;
        };
      });
      ctx.on('page',p=>p.on('pageerror',e=>errors.push(String(e))));return ctx;
    }
    const desktop=await context(),page=await desktop.newPage(),mobile=await context({viewport:{width:390,height:844},isMobile:true,deviceScaleFactor:1}),phone=await mobile.newPage();
    for(const p of [page,phone])p.setDefaultTimeout(7500);
    const box=(p,id)=>p.locator('[data-interaction-slot="'+id+'"]').first();
    const like=(p,id)=>box(p,id).locator('[data-ri-like]');
    const thread=(p,id)=>box(p,id).locator('[data-ri-thread]');
    async function verifyToolbar(p,id,expected,theme='light'){
      await waitText(p,'[data-interaction-slot="'+id+'"] .ri-thread-count',expected);
      const bar=box(p,id);
      const metrics=await bar.evaluate(el=>{
        const like=el.querySelector('[data-ri-like]'),thread=el.querySelector('[data-ri-thread]'),icon=thread.querySelector('.ri-thread-icon'),count=thread.querySelector('.ri-thread-count');
        const rect=x=>{const r=x.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,cy:r.y+r.height/2}};
        return {dots:el.querySelectorAll('.ri-sep').length,text:thread.textContent.trim(),label:thread.getAttribute('aria-label'),
          iconTag:icon.tagName.toLowerCase(),iconHidden:icon.getAttribute('aria-hidden'),fill:getComputedStyle(icon).fill,stroke:getComputedStyle(icon).stroke,
          heart:rect(like.querySelector('.ri-like-heart')),likeCount:rect(like.querySelector('.ri-like-count')),
          bubble:rect(icon),bubbleCount:rect(count),like:rect(like),thread:rect(thread)};
      });
      assert.equal(metrics.dots,0);assert.equal(metrics.text,expected);
      assert.match(metrics.label,new RegExp(expected==='—'?'数量暂不可用':'查看这份资料的评论，'+expected+' 条'));
      assert.equal(metrics.iconTag,'svg');assert.equal(metrics.iconHidden,'true');assert.equal(metrics.fill,'none');assert.notEqual(metrics.stroke,'none');
      assert.ok(metrics.bubble.w>=12&&metrics.bubble.h>=12&&metrics.thread.h>=30&&metrics.like.h>=30);
      assert.ok(Math.abs(metrics.bubble.cy-metrics.bubbleCount.cy)<=3 && Math.abs(metrics.heart.cy-metrics.bubble.cy)<=3,'Consistent alignment across compact toolbar');
      toolbarLayout.push({id,theme,viewport:p.viewportSize(),metrics});
    }

    const waitText=(p,selector,expected)=>p.waitForFunction(([sel,str])=>Array.from(document.querySelectorAll(sel)).some(e=>e.textContent.trim()===str),[selector,expected]);
    async function waitLike(p,id,n){try{await waitText(p,'[data-interaction-slot="'+id+'"] [data-ri-like]',n)}catch(e){console.error('Expected',id,n,'in',p.url(),'control:',await like(p,id).allTextContents(),'requests blocked',external,'JS errors',errors,'body:',(await p.locator('body').innerText()).slice(0,1200));throw e}}
    const detail=(id,legacy=false)=>origin+(legacy?'/anki-pipeline':'')+'/resources/'+id+'/';
    async function verifyDiscussionVisible(p){
      const panel=p.locator('#resource-comments');
      assert.equal(await panel.evaluate(el=>el.tagName),'SECTION');
      assert.equal(await panel.locator(':scope > summary,.ri-chevron').count(),0,'Discussion itself must not offer folding');
      assert.ok(await panel.evaluate(e=>getComputedStyle(e).display!=='none' && !e.hidden));
      return panel;
    }

    const submit=async(p,body)=>{await p.locator('.ri-compose [name="body"]').first().fill(body);await p.locator('.ri-compose [data-ri-submit]').first().click();await waitText(p,'.ri-comment-text',body)};
    async function identify(p,id){await p.locator('.ri-local > summary').click();await p.locator('[data-ri-local-identity="'+id+'"]').click();await p.waitForFunction(id=>document.querySelector('.ri-identity')?.textContent.includes('local-'+id),id)}
    async function shot(p,file,focus,crop=false){
      if(!evidence)return;
      await focus.waitFor({state:'visible'});
      const original=p.viewportSize();let resized=false;
      await focus.evaluate(e=>{document.documentElement.style.scrollBehavior='auto';e.scrollIntoView({block:'center',behavior:'instant'})});
      let rect=await focus.boundingBox();assert.ok(rect&&rect.width>20&&rect.height>10);
      const opts={path:path.join(evidence,file),animations:'disabled'};
      if(crop){
        // A sticky site header must never obscure the photographed panel.
        // Use a taller real desktop viewport, without altering page DOM or CSS, then crop its real pixels.
        if(rect.height+220>original.height){await p.setViewportSize({width:original.width,height:Math.ceil(rect.height+240)});resized=true}
        await focus.evaluate(e=>{const r=e.getBoundingClientRect();window.scrollBy(0,r.top-120)});
        rect=await focus.boundingBox();
        const vp=p.viewportSize();assert.ok(rect&&rect.y>=0&&rect.y+rect.height<=vp.height+1,'Complete crop in real viewport: '+file);
        await p.screenshot({...opts,clip:{x:Math.max(0,rect.x),y:Math.max(0,rect.y),width:rect.width,height:rect.height}});
      }else {
        assert.ok(rect.y>=0&&rect.y+rect.height<=original.height+1,'Screenshot target must be within viewport: '+file);
        await p.screenshot(opts);
      }
      if(resized)await p.setViewportSize(original);
      screens.push(file);
    }
    if(process.env.PREVIEW_DEBUG)page.on('response',async r=>{if(r.url().includes('/api/interactions/')||r.status()>=400)console.log(r.status(),r.url(),(await r.text().catch(()=>'' )).slice(0,200))});
    await page.bringToFront();await page.goto(detail(math));await waitLike(page,math,'♡ 0');
    assert.equal(await page.evaluate(()=>document.visibilityState),'visible');
    await verifyToolbar(page,math,'0');
    const direct=await page.locator('a[href*="/releases/download/"]').first().getAttribute('href');assert.match(direct,/^https:\/\/github\.com\/CHNragdoll\/anki-pipeline\/releases\/download\/math-exams\/.*\.pdf$/i);
    const oldCount=await page.locator('[data-download-count]').first().textContent();
    assert.deepEqual(await page.evaluate(()=>window.__observedInteractionMotion),[],'No motion for first paint');
    await page.evaluate(()=>{
      // Native rendering-frame sampling; keep the actual Animation handles even after finish.
      window.__particleFrames=[];window.__particleSampleDone=false;
      let seenParticle=false,seenLayer=false,start=performance.now();
      requestAnimationFrame(function sample(t){
        const layerCount=document.querySelectorAll('.ri-burst').length,particles=Array.from(document.querySelectorAll('.ri-particle')).map((p,index)=>{
          const a=window.__particleHandles.get(p),st=getComputedStyle(p);
          return {index,shape:p.dataset.shape,opacity:Number(st.opacity),transform:st.transform,time:a?.currentTime,duration:a?.effect?.getTiming().duration,state:a?.playState};
        });
        if(particles.length)seenParticle=true;if(layerCount)seenLayer=true;
        window.__particleFrames.push({elapsed:Math.round(t-start),layerCount,particles});
        if(seenParticle&&seenLayer&&!layerCount){window.__particleSampleDone=true;return}
        if(t-start<3000)requestAnimationFrame(sample);
      });
    });
    // Hold the real Worker response for one second. No synthetic success payload: route.fetch hits isolated D1.
    const likeEndpoint='**/api/interactions/likes/'+math;
    let delayedRequests=0,putStatus=0,holdMs=0;
    const delayAck=async route=>{
      if(route.request().method()!=='PUT')return route.continue();
      delayedRequests++;mutations.push('PUT /api/interactions/likes/'+math);
      const real=await route.fetch();putStatus=real.status();
      const since=performance.now();await new Promise(r=>setTimeout(r,1000));holdMs=performance.now()-since;
      await route.fulfill({response:real});
    };
    await page.route(likeEndpoint,delayAck);
    await like(page,math).click();await waitLike(page,math,'♥ 0');
    assert.equal(await like(page,math).getAttribute('aria-busy'),'true');
    assert.ok(await like(page,math).isDisabled());
    const firstClick=await page.evaluate(()=>window.__likeClicks[0]);
    assert.equal(firstClick.trusted,true);
    likeMotion.on=await page.evaluate(()=>window.__observedInteractionMotion);
    assert.equal(likeMotion.on.filter(x=>x.part.includes('ri-like-heart')).length,1,'One heart starts immediately on the trusted click');
    assert.equal(likeMotion.on.filter(x=>x.part.includes('ri-like-count')).length,1,'One number starts moving on the trusted click, without changing its value');
    assert.equal(likeMotion.on.filter(x=>x.part.includes('ri-particle')).length,8,'Eight particles on the tapped resource');
    assert.ok(likeMotion.on.filter(x=>x.part.includes('ri-particle')).every(x=>x.fill==='forwards'),'Completed particles cannot revert to the initial CSS frame');
    assert.ok(likeMotion.on.every(x=>x.pressed==='true' && Number.isFinite(x.durationMs)&&x.durationMs<=600));
    assert.equal(await like(page,math).locator('.ri-burst .ri-particle').count(),8);
    assert.equal(await page.locator('.ri-burst').count(),1,'Only clicked item gets a particle layer');
    assert.equal(await like(page,math).locator('.ri-burst').getAttribute('aria-hidden'),'true');
    assert.ok(likeMotion.on.every(x=>Number.isFinite(x.clickToStartMs)&&x.clickToStartMs>=0&&x.clickToStartMs<50),'Local feedback should begin within the click turn, not the network delay');
    if(evidence){
      // Capture the live effect before the real response arrives; the confirmed text is still zero.
      await page.screenshot({path:path.join(evidence,'desktop-like-burst-before-ack.png'),animations:'allow'});screens.push('desktop-like-burst-before-ack.png');
    }
    const coords=await like(page,math).boundingBox();await page.mouse.click(coords.x+coords.width/2,coords.y+coords.height/2);
    assert.equal(await like(page,math).getAttribute('aria-busy'),'true','Rapid duplicate clicks are blocked while the real request is pending');
    await waitLike(page,math,'♥ 0');
    await page.waitForFunction(()=>window.__particleFrames.some(f=>f.layerCount===1&&f.particles.length===0),null,{timeout:2500});
    if(evidence){await page.screenshot({path:path.join(evidence,'desktop-like-tail-after.png'),animations:'allow'});screens.push('desktop-like-tail-after.png')}
    await page.waitForFunction(()=>window.__particleSampleDone,null,{timeout:2500});
    const particleFrames=await page.evaluate(()=>window.__particleFrames);
    assert.ok(particleFrames.some(f=>f.particles.length===8&&f.particles.some(p=>p.opacity>0)));
    const finished=particleFrames.flatMap(f=>f.particles.filter(p=>p.state==='finished'||Number.isFinite(p.time)&&p.time>=p.duration).map(p=>({frame:f.elapsed,...p})));
    assert.ok(finished.every(p=>p.opacity<=.01),'Any frame retaining a finished particle must be fully transparent: '+JSON.stringify(finished.filter(p=>p.opacity>.01)));
    assert.equal(particleFrames.at(-1).layerCount,0);
    assert.equal(await page.locator('.ri-burst').count(),0);likeMotion.cleaned=true;
    const finishedAtNativeEvent=await page.evaluate(()=>window.__particleFinishes);
    assert.equal(finishedAtNativeEvent.length,8,'Every actual particle reached its native finish event');
    assert.ok(finishedAtNativeEvent.every(p=>p.connected&&p.opacity<=.01&&p.time>=p.duration),'All eight particles fully transparent on native finish before removal');
    const particleTail={frames:particleFrames.length,finishedSamples:finished.length,finishedAtNativeEvent,visibleFinished:finished.filter(p=>p.opacity>.01),emptyLayerFrames:particleFrames.filter(f=>f.layerCount===1&&f.particles.length===0).length};
    likeMotion.tail=particleTail;
    if(evidence)await fs.writeFile(path.join(evidence,'like-tail-after.json'),JSON.stringify({time:new Date().toISOString(),...particleTail,particleFrames},null,2)+'\n');
    assert.ok(likeMotion.on.some(x=>x.part.includes('ri-like-heart') && x.pressed==='true' && x.keyframes.length>0));
    assert.ok(likeMotion.on.some(x=>x.part.includes('ri-like-count') && x.pressed==='true' && x.keyframes.length>0));
    assert.equal(await like(page,math).getAttribute('aria-busy'),'true','Animation cleanup may finish before the slow acknowledgement');
    assert.equal(await like(page,math).locator('.ri-like-count').textContent(),'0');
    await waitLike(page,math,'♥ 1');assert.equal(await like(page,math).getAttribute('aria-busy'),null);
    const ackAt=await page.evaluate(()=>performance.now()),motionsAfterAck=await page.evaluate(()=>window.__observedInteractionMotion.length);
    assert.equal(putStatus,200);assert.equal(delayedRequests,1);assert.ok(holdMs>=990);assert.equal(motionsAfterAck,likeMotion.on.length,'Network acknowledgement must not replay animations');
    likeMotion.delayedAck={holdMs,clickToHeartMs:likeMotion.on.find(x=>x.part.includes('ri-like-heart')).clickToStartMs,clickToAckObservedMs:ackAt-firstClick.at,
      confirmedBefore:0,confirmedAfter:1,duplicateRequests:delayedRequests,animationsBeforeAck:likeMotion.on.length,animationsAfterAck:motionsAfterAck};
    if(evidence)await shot(page,'desktop-like-count-after-ack.png',box(page,math),true);
    await page.unroute(likeEndpoint,delayAck);
    await like(page,math).click();await waitLike(page,math,'♡ 0');
    // Separate network-off scenario. Abort the PUT before any backend mutation; optimistic heart must roll back.
    const failAck=async route=>{await new Promise(r=>setTimeout(r,300));await route.abort('failed')};
    await page.route(likeEndpoint,failAck);
    await like(page,math).click();await waitLike(page,math,'♥ 0');
    assert.equal(await like(page,math).getAttribute('aria-busy'),'true');assert.equal(await page.locator('.ri-burst').count(),1);
    await box(page,math).getByRole('button',{name:/互动暂不可用/}).waitFor();
    await waitLike(page,math,'♡ 0');assert.equal(await like(page,math).getAttribute('aria-busy'),null);assert.equal(await page.locator('.ri-burst').count(),0);
    await page.unroute(likeEndpoint,failAck);
    await box(page,math).getByRole('button',{name:/互动暂不可用/}).click();await like(page,math).waitFor({state:'visible'});
    await page.waitForFunction(()=>!document.querySelector('[data-ri-like]').disabled);
    await waitLike(page,math,'♡ 0');likeMotion.failedRollsBack=true;

    await like(page,math).click();await waitLike(page,math,'♥ 1');
    await page.locator('.ri-burst').waitFor({state:'attached'});
    await like(page,math).click();await waitLike(page,math,'♡ 0');
    assert.equal(await page.locator('.ri-burst').count(),0,'Undo during animation clears every particle');
    await like(page,math).click();await waitLike(page,math,'♥ 1');
    assert.equal(await page.locator('.ri-burst').count(),1,'A later tap creates only its own burst');
    assert.equal(await page.locator('.ri-burst .ri-particle').count(),8);
    await page.locator('.ri-burst').waitFor({state:'detached',timeout:2500});likeMotion.rapidUndoAndRelike=true;
    await page.reload();await waitLike(page,math,'♥ 1');await shot(page,'desktop-math-like.png',box(page,math));assert.equal(await page.locator('[data-download-count]').first().textContent(),oldCount);
    await page.goto(origin+'/catalog/math/');await waitLike(page,math,'♥ 1');await like(page,math).click();await waitLike(page,math,'♡ 0');
    likeMotion.off=await page.evaluate(()=>window.__observedInteractionMotion);
    assert.equal(likeMotion.off.filter(x=>x.part.includes('ri-particle')).length,0,'Undo has no celebratory particles');
    assert.ok(likeMotion.off.some(x=>x.part.includes('ri-like-heart') && x.pressed==='false'));
    assert.ok(likeMotion.off.every(x=>x.durationMs<=Math.max(...likeMotion.on.map(y=>y.durationMs))),'Undo should remain subtle');
    await thread(page,math).click();await page.waitForURL(detail(math)+'#resource-comments');
    await verifyDiscussionVisible(page);
    await phone.bringToFront();await phone.emulateMedia({reducedMotion:'reduce'});await phone.goto(detail(math));await waitLike(phone,math,'♡ 0');
    await like(phone,math).click();await waitLike(phone,math,'♥ 1');await like(phone,math).click();await waitLike(phone,math,'♡ 0');
    likeMotion.reduced=await phone.evaluate(()=>window.__observedInteractionMotion);assert.deepEqual(likeMotion.reduced,[]);assert.equal(await phone.locator('.ri-burst').count(),0);
    await phone.emulateMedia({reducedMotion:'no-preference'});
    await page.bringToFront();await page.goto(origin+'/math/');await waitLike(page,math,'♡ 0');
    await page.goto(detail(math));await waitLike(page,math,'♡ 0');pass('1000ms真实响应延迟下点赞即时动效、计数只在确认后改变、失败回退和重复点击；数学一跨页面同计数');
    await page.goto(detail(member));await waitLike(page,zip,'♡ 0');await verifyToolbar(page,zip,'0');
    await verifyDiscussionVisible(page);
    await thread(page,zip).click();await page.waitForURL(detail(member)+'#resource-comments');await verifyDiscussionVisible(page);
    assert.equal(await page.locator('#resource-comments').getAttribute('data-slot'),zip);
    await like(page,zip).click();await waitLike(page,zip,'♥ 1');
    await identify(page,'reader1');assert.match(await page.locator('.ri-identity').textContent(),/本地测试身份/);assert.match(await page.locator('.ri-identity').textContent(),/local-reader1/);
    const sample='本机验收：整包更新后，请保留此条资料反馈。\n如果校对时发现数学一第 17 题的解答存在差异，建议附上对应的年份、页码和资料版次，以便维护者复核。';
    await page.locator('.ri-compose [name="category"]').first().selectOption('correction');
    await page.locator('.ri-compose [name="year"]').first().fill('2027');
    await page.locator('.ri-compose [name="question"]').first().fill('数学一第 17 题');
    await submit(page,sample);
    await page.goto(detail(zip));await waitLike(page,zip,'♥ 1');const defaultDiscussion=await verifyDiscussionVisible(page);
    await defaultDiscussion.scrollIntoViewIfNeeded();await waitText(page,'.ri-comment-text',sample);
    assert.equal(new URL(page.url()).hash,'','Reading default-open comments needs no click or hash');await verifyToolbar(page,zip,'1');
    await shot(page,'desktop-toolbar-comment.png',box(page,zip),true);
    await page.evaluate(()=>{document.documentElement.dataset.theme='dark'});
    await verifyToolbar(page,zip,'1','dark');await shot(page,'desktop-toolbar-comment-dark.png',box(page,zip),true);
    await page.evaluate(()=>{document.documentElement.dataset.theme='light'});
    const commentId=await page.locator('[data-ri-comment-id]').first().getAttribute('data-ri-comment-id');assert.ok(commentId);
    const commentCard=page.locator('[data-ri-comment-id]').first();
    assert.match(await commentCard.textContent(),/留言时版本：.*\.zip/i);
    assert.match(await commentCard.textContent(),/勘误/);assert.match(await commentCard.textContent(),/2027/);
    assert.match(await commentCard.textContent(),/数学一第 17 题/);
    async function verifyCommentLayout(p,theme){
      const panel=p.locator('#resource-comments'),card=panel.locator('[data-ri-comment-id]').first();
      await card.waitFor({state:'visible'});
      const dims=await card.evaluate(c=>{
        const root=c.closest('#resource-comments'),avatar=c.querySelector('.ri-avatar'),body=c.querySelector('.ri-comment-text'),version=c.querySelector('.ri-version');
        const box=e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right,width:r.width,height:r.height,clientWidth:e.clientWidth,scrollWidth:e.scrollWidth}};
        return {panel:box(root),card:box(c),avatar:box(avatar),body:box(body),version:box(version)};
      });
      assert.equal(await p.locator('#resource-comments .ri-avatar img').count(),0,'Local fixture identities use local avatar fallback; no GitHub avatar request');
      assert.equal(await p.locator('#resource-comments :is(a.ri-avatar,a.ri-author-name)').count(),0,'Local simulated author identities cannot link to real GitHub profiles');
      assert.ok(await p.locator('#resource-comments .ri-author .ri-author-name').first().evaluate(e=>e.tagName==='STRONG'));

      assert.ok(dims.avatar.width>=24&&dims.avatar.height>=24&&Math.abs(dims.avatar.width-dims.avatar.height)<=1,'Square visual avatar');
      for(const k of ['body','version'])assert.ok(dims[k].left>=dims.card.left-1&&dims[k].right<=dims.card.right+1&&dims[k].scrollWidth<=dims[k].clientWidth+2,'Visible comment '+k+' without horizontal overflow');
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      commentLayout.push({viewport:p.viewportSize(),theme,measurements:dims});
    }
    await page.locator('.ri-compose textarea').first().focus();await page.keyboard.press('Tab');
    assert.ok(await page.evaluate(()=>document.activeElement.closest('.ri-compose')!==null && document.activeElement.matches(':focus-visible')),'Keyboard advances to visible comment form focus');
    // Preserve the real hover state that previously made the primary button white-on-white.
    const primary=page.locator('.ri-compose [data-ri-submit]').first();
    for(const theme of ['light','dark']){
      await page.evaluate(v=>{document.documentElement.dataset.theme=v},theme);
      await verifyCommentLayout(page,theme);await primary.hover();
      const ratio=await primary.evaluate(b=>{
        const c=getComputedStyle(b),rgb=v=>v.match(/[.0-9]+/g).map(Number);
        const lum=c=>{const a=c.slice(0,3).map(v=>{v/=255;return v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4});return a[0]*0.2126+a[1]*0.7152+a[2]*0.0722};
        const fg=rgb(c.color),bg=rgb(c.backgroundColor);if((bg[3]??1)<0.99)return 0;
        const a=lum(fg),d=lum(bg);return (Math.max(a,d)+0.05)/(Math.min(a,d)+0.05);
      });
      assert.ok(ratio>=4.5,'Readable submit on '+theme+' hover; ratio='+ratio);buttonContrast.push({theme,hover:ratio});
      if(theme==='dark')await shot(page,'desktop-zip-thread-dark.png',page.locator('#resource-comments'),true);
    }
    await page.evaluate(()=>{document.documentElement.dataset.theme='light'});
    await shot(page,'desktop-zip-thread.png',page.locator('#resource-comments'),true);pass('ZIP 成员与父包共用点赞及留言；留言保存真实 ZIP 版本');
    await phone.goto(detail(math));await waitLike(phone,math,'♡ 0');await shot(phone,'mobile-math-controls.png',box(phone,math));
    await phone.goto(detail(zip)+'#resource-comments');await waitLike(phone,zip,'♡ 1');await waitText(phone,'.ri-comment-text',sample);await verifyToolbar(phone,zip,'1');await shot(phone,'mobile-toolbar-comment.png',box(phone,zip),true);
    assert.equal(await phone.getByRole('button',{name:'编辑',exact:true}).count(),0);
    await identify(phone,'reader2');assert.equal(await phone.getByRole('button',{name:'编辑',exact:true}).count(),0);
    await phone.getByRole('button',{name:'回复',exact:true}).click();
    const reply='本机验收回复。';const replyForm=phone.locator('[data-ri-comment-id] .ri-compose');
    await replyForm.locator('textarea').fill(reply);await replyForm.locator('[data-ri-submit]').click();await waitText(phone,'.ri-comment-text',reply);
    await verifyCommentLayout(phone,'light');
    await shot(phone,'mobile-zip-composer.png',phone.locator('#resource-comments .ri-composer'),true);
    await shot(phone,'mobile-zip-reply.png',phone.locator('.ri-comment-text').filter({hasText:reply}));
    await phone.evaluate(()=>{document.documentElement.dataset.theme='dark'});
    await verifyCommentLayout(phone,'dark');
    await shot(phone,'mobile-zip-reply-dark.png',phone.locator('.ri-comment-text').filter({hasText:reply}));
    await phone.evaluate(()=>{document.documentElement.dataset.theme='light'});
    assert.ok(await phone.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));pass('手机访客可读、模拟其他读者可回复但不能编辑原文，390px 无横向溢出');
    await page.goto(detail(zip,true)+'#resource-comments');await waitText(page,'.ri-comment-text',sample);await verifyToolbar(page,zip,'2');
    const legacyLike=like(page,zip);assert.equal(await legacyLike.evaluate(n=>n.tagName),'A');
    assert.equal(await legacyLike.getAttribute('href'),detail(zip)+'#resource-comments');assert.equal(await page.locator('.ri-compose').count(),0);pass('旧官网路径可读共享留言；点赞和写入指向新官网对应资源');
    await page.goto(detail(zip)+'#resource-comments');await identify(page,'owner');assert.match(await page.locator('.ri-identity').textContent(),/本地测试身份/);assert.match(await page.locator('.ri-identity').textContent(),/local-owner/);assert.match(await page.locator('.ri-identity').textContent(),/维护者|管理员/);
    await page.getByRole('button',{name:'隐藏',exact:true}).first().click();await waitText(page,'.ri-badges','已隐藏');
    await phone.reload();await phone.locator('.ri-list-note').filter({hasText:'还没有留言'}).waitFor();assert.equal(await phone.locator('[data-ri-comment-id]').count(),0);
    await page.getByRole('button',{name:'恢复显示',exact:true}).click();await waitText(page,'.ri-comment-text',sample);
    await phone.reload();await waitText(phone,'.ri-comment-text',sample);
    // Use the actual simulated owner session to verify the public attribution badge; ordinary text cannot create it.
    await page.getByRole('button',{name:'置顶',exact:true}).first().click();await page.getByRole('button',{name:'取消置顶',exact:true}).waitFor();
    await page.getByRole('button',{name:'标为已修正',exact:true}).first().click();await page.getByRole('button',{name:'撤销已修正',exact:true}).waitFor();
    const ownerResponse='本机验收：维护者已收到勘误，谢谢反馈。';await submit(page,ownerResponse);
    const ownerCard=page.locator('[data-ri-comment-id]').filter({has:page.locator('.ri-comment-text').filter({hasText:ownerResponse})}).first();
    assert.match(await ownerCard.locator('.ri-author').textContent(),/local-owner/);
    assert.equal(await ownerCard.locator('.ri-author .ri-badge').filter({hasText:'维护者'}).count(),1);
    await phone.reload();await waitText(phone,'.ri-comment-text',ownerResponse);
    const publicOwner=phone.locator('[data-ri-comment-id]').filter({has:phone.locator('.ri-comment-text').filter({hasText:ownerResponse})}).first();
    assert.equal(await publicOwner.locator('.ri-author .ri-badge').filter({hasText:'维护者'}).count(),1);
    assert.equal(await phone.locator('.ri-author').filter({hasText:'local-reader1'}).locator('.ri-badge').filter({hasText:'维护者'}).count(),0);
    assert.equal(await phone.locator('.ri-avatar img').count(),0);assert.equal(await phone.locator('#resource-comments :is(a.ri-avatar,a.ri-author-name)').count(),0);
    await shot(page,'desktop-owner-discussion.png',page.locator('#resource-comments'),true);
    pass('维护者隐藏/恢复、置顶/标修正、真实维护者标识公开同步；普通读者不具维护者标识');
    // Featured recommendations are navigation cards, not individual download controls.
    const featured='redbook2028.anki', featuredDestinations=['/catalog/annual2027/','/catalog/notes/','/catalog/translation/','/resources/'+featured+'/'];
    async function verifyFeatured(p){
      const cards=p.locator('.features > a');
      assert.equal(await cards.count(),4,'Four direct-link cards, no extra wrapper');
      assert.equal(await p.locator('.features > *').count(),4);
      assert.equal(await p.locator('.features :is([data-interaction-slot],[data-ri-like],[data-ri-thread],.ri-toolbar,.ri-feature)').count(),0);
      const metrics=await cards.evaluateAll(links=>links.map(a=>{
        const r=a.getBoundingClientRect();return {href:new URL(a.href).pathname,width:r.width,height:r.height,top:r.top};
      }));
      assert.deepEqual(metrics.map(x=>x.href),featuredDestinations,'Original four featured destinations, in original order');
      assert.ok(metrics.every(x=>x.width>100&&x.height>80&&Math.abs(x.width-metrics[0].width)<=1));
      if(p.viewportSize().width>1190){
        assert.ok(metrics.every(x=>Math.abs(x.top-metrics[0].top)<=1 && Math.abs(x.height-metrics[0].height)<=1),'Four desktop cards in one row at equal height');
      }else assert.ok(metrics.every((x,i)=>!i || x.top>metrics[i-1].top),'Phone shows four stacked cards');
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      featuredLayouts.push({path:new URL(p.url()).pathname,viewport:p.viewportSize(),cards:metrics});
    }
    await page.goto(origin+'/');await verifyFeatured(page);
    await shot(page,'desktop-home-featured.png',page.locator('#picks'));
    await phone.goto(origin+'/');await verifyFeatured(phone);
    await shot(phone,'mobile-home-featured.png',phone.locator('#picks'),true);
    await page.goto(origin+'/catalog/featured/');await verifyFeatured(page);
    await shot(page,'desktop-featured-page.png',page.locator('.features'));
    // Follow the original fourth card by actual button click; verify interactions remain on the resource block.
    await Promise.all([page.waitForURL(detail(featured)),page.locator('.features > a').last().click()]);
    await waitLike(page,featured,'♡ 0');await like(page,featured).click();await waitLike(page,featured,'♥ 1');await page.reload();await waitLike(page,featured,'♥ 1');
    await page.goto(origin+'/');await verifyFeatured(page);
    pass('首页与精选专页四卡原样等高、移动端纵排、无互动且链接正常；红宝书实际资料块点赞仍有效');
    const offline=await context(),fall=await offline.newPage();await fall.route('**/api/interactions/**',r=>r.abort());
    await fall.goto(detail(math));await fall.getByRole('button',{name:/互动暂不可用/}).first().waitFor();assert.equal(await fall.locator('a[href*="/releases/download/"]').first().getAttribute('href'),direct);
    await verifyToolbar(fall,math,'—');
    const noop=await context({javaScriptEnabled:false}),raw=await noop.newPage();await raw.goto(detail(math));assert.equal(await raw.locator('a[href*="/releases/download/"]').first().getAttribute('href'),direct);
    pass('互动 API 故障和禁用 JavaScript 时真实 Release 直链仍保留，没有实际发起下载');
    const oldBlocked=preview.blocked.slice();await preview.close();preview=null;
    preview=await startPreview({state:temp,port:runPort,generate:false});
    await phone.goto(detail(zip)+'#resource-comments');await waitText(phone,'.ri-comment-text',sample);await waitLike(phone,zip,'♡ 1');
    assert.equal(preview.origin,origin);pass('重新启动同一本地 D1 后点赞和讨论保留');
    assert.deepEqual(oldBlocked.concat(preview.blocked),[]);assert.deepEqual(tracked,[]);assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
    pass('真实浏览器零外链请求、零线上下载计数请求、Worker 零外部 fetch、零未捕获页面异常');
    const summary={time:new Date().toISOString(),checks,screens,buttonContrast,likeMotion,featuredLayouts,commentLayout,toolbarLayout,mutations,remoteRequests:external,trackingRequests:tracked,pageErrors:errors,
      environment:'loopback + generated official pages + actual Worker + Miniflare D1 + isolated synthetic test roles; no real GitHub OAuth or production deployment'};
    if(evidence)await fs.writeFile(path.join(evidence,'e2e.json'),JSON.stringify(summary,null,2)+'\n');
    console.log(JSON.stringify(summary));
  }finally{await browser?.close();await preview?.close();await fs.rm(temp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
