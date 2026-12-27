/* Per-download-block discussion. Text from the API is always inserted as text. */
(() => {
  'use strict'
  const I=window.ResourceInteractions, panel=document.getElementById('resource-comments')
  if(!I||!panel) return
  const {el,request,legacy,local}=I, slot=panel.dataset.slot
  const route='comments/'+encodeURIComponent(slot), host=panel.querySelector('[data-ri-comments]')
  const status=el('p','','ri-status'), identity=el('div',null,'ri-identity'), compose=el('div',null,'ri-composer'), list=el('div',null,'ri-list')
  status.setAttribute('role','status');status.setAttribute('aria-live','polite')
  function icon(path,cls) {
    const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),drawing=document.createElementNS(ns,'path')
    svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','ri-icon '+(cls||''));svg.setAttribute('aria-hidden','true')
    drawing.setAttribute('d',path);svg.append(drawing);return svg
  }
  const heading=panel.querySelector(':scope > .ri-panel-heading'), headingText=el('span','资料评论','ri-heading-text')
  const count=el('span',null,'ri-topic-count');count.hidden=true
  const bubble=icon('M20 11.5a7.5 7.5 0 0 1-7.5 7.5H8l-4.5 3v-5.5A7.5 7.5 0 0 1 9 4h3.5a7.5 7.5 0 0 1 7.5 7.5zM8.25 10h7.5M8.25 14h4.5','ri-heading-icon')
  if(heading)heading.replaceChildren(bubble,headingText,count)
  const listHeader=el('div',null,'ri-list-heading'), listTitle=el('h3','全部留言'), order=el('span','置顶优先 · 最新发布','ri-order')
  listHeader.append(listTitle,order)
  list.append(el('p','正在读取留言…','ri-list-note ri-loading'))
  host.append(identity,compose,status,listHeader,list)
  function tell(message,error=false){status.textContent=message;status.classList.toggle('ri-status-error',error)}
  const githubId=user => {
    const id=String(user?.id||'')
    return /^[1-9]\d{0,15}$/.test(id) && Number.isSafeInteger(Number(id)) ? id : null
  }
  const githubLogin=user => {
    const name=String(user?.login||'')
    return /^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$/.test(name)?name:null
  }
  const testIdentity=user=>local && /^test-(reader[12]|owner)$/.test(String(user?.id||''))
  function githubProfile(user) {
    const name=githubLogin(user)
    return !local && githubId(user) && name?'https://github.com/'+encodeURIComponent(name):null
  }
  function profileLink(node,url) {
    node.href=url;node.target='_blank';node.rel='noopener noreferrer'
    return node
  }
  function avatar(user) {
    const login=String(user?.login||'删').trim()
    const mock=testIdentity(user)?login.match(/^local-reader([12])$/):null
    const letter=mock?'R'+mock[1]:Array.from(testIdentity(user)?login.replace(/^local-/,''):login)[0]||'—'
    const url=githubProfile(user)
    const node=el(url?'a':'span',letter.toUpperCase(),'ri-avatar')
    if(url) {
      profileLink(node,url)
      node.setAttribute('aria-label','在 GitHub 查看 '+user.login+' 的主页')
      node.title='GitHub 主页：'+user.login
    } else node.setAttribute('aria-hidden','true')
    const id=!local && githubId(user)
    if(id) {
      const img=el('img',null,'ri-avatar-image');img.alt='';img.width=80;img.height=80
      img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer'
      img.addEventListener('load',()=>{img.classList.add('ri-avatar-loaded')},{once:true})
      img.addEventListener('error',()=>img.remove(),{once:true})
      node.append(img);img.src='https://avatars.githubusercontent.com/u/'+id+'?s=80'
    }
    return node
  }
  function profile(user,fallback,cls='ri-author-name') {
    const url=githubProfile(user)
    const node=el(url?'a':'strong',String(user?.login||fallback),cls)
    if(url)profileLink(node,url)
    return node
  }
  const categories={question:'提问',correction:'勘误',feedback:'使用反馈',other:'其他'}
  let reported=false,started=false,session=null, rootsRevision=0,identityRevision=0
  const button=(name,fn,cls) => {
    const b=el('button',name,cls);b.type='button'
    b.onclick=async()=>{if(b.disabled)return;b.disabled=true
      try{await fn()}catch(e){inform(e)}finally{b.disabled=false}}
    return b
  }
  function inform(e) {
    const messages={login_required:'请先登录 GitHub 再操作。',unauthorized:'登录已失效，请重新登录。',forbidden:'当前账号没有此权限。',
      csrf:'登录状态已变化，请重新加载页面后再试。',csrf_invalid:'登录状态已变化，请重新加载页面后再试。',rate_limited:'操作太频繁，请稍后再试。',
      invalid_body:'请检查留言内容及长度。',already_reported:'你已举报过这条留言。',not_found:'该留言可能已被删除。',login_unavailable:'这里尚未配置 GitHub 登录。'}
    tell(messages[e?.message]||'操作未完成，请稍后重试。',true)
  }
  const mutate=(url,method,body)=>request(url,{method,body,token:session?.csrfToken})
  const link=(name,url)=>{const a=el('a',name,'ri-login');a.href=url;return a}
  const field=(name,node)=>{const l=el('label',name);l.append(node);return l}
  const logged=()=>!!session?.authenticated && !legacy
  const loginLink=()=>link('用 GitHub 登录','/api/interactions/auth/login?return='+encodeURIComponent(location.pathname+location.search+'#resource-comments'))
  function paintIdentity(failed=false) {
    identity.replaceChildren();compose.replaceChildren()
    identity.classList.toggle('ri-identity-guest',!logged())
    const row=el('div',null,'ri-identity-row'),copy=el('div',null,'ri-identity-copy'),actions=el('div',null,'ri-identity-actions')
    if(legacy) {
      copy.append(el('strong','欢迎阅读讨论'),el('p','旧官网支持阅读留言。点赞或参与讨论，请前往新官网。'))
      actions.append(link('在新官网打开此页',I.returnUrl()))
      row.append(copy,actions);identity.append(row);return
    }
    if(failed) {
      copy.append(el('strong','登录状态暂不可用'),el('p','仍可阅读留言。'))
      actions.append(button('重试',loadIdentity))
      row.append(copy,actions);identity.append(row);return
    }
    if(logged()) {
      const isTest=local && session.testAuthEnabled
      const label=el('div',null,'ri-signed-name');label.append(profile(session.user,'读者'))
      if(session.user?.isOwner) label.append(el('span','维护者','ri-badge ri-badge-accent'))
      copy.append(label,el('p',isTest?'本地测试身份 · 非真实 GitHub 登录':'已通过 GitHub 登录'))
      row.append(avatar(session.user))
      actions.append(button('退出',async()=>{await mutate('auth/logout','POST',{});await loadIdentity();await loadRoots()},'ri-quiet'))
      compose.append(form())
    } else {
      copy.append(el('strong','参与这份资料的讨论'),el('p','所有人都可阅读留言。登录后可留言或回复。'))
      if(session?.loginAvailable) actions.append(loginLink())
      else copy.append(el('p','此环境尚未启用真实 GitHub 登录。','ri-environment-note'))
    }
    if(session?.user?.isOwner) {
      const reports=button(reported?'返回全部留言':'查看被举报留言',async()=>{reported=!reported;paintIdentity();await loadRoots()},'ri-quiet')
      reports.setAttribute('aria-pressed',String(reported));actions.prepend(reports)
    } else reported=false
    row.append(copy,actions);identity.append(row)
    if(local && session?.testAuthEnabled) {
      const box=el('details',null,'ri-local'),sum=el('summary','仅本机：切换测试身份（非 GitHub 登录）')
      const actions=el('div',null,'ri-tools')
      for(const [id,text] of [['reader1','测试读者 1'],['reader2','测试读者 2'],['owner','测试维护者']]){
        const b=button(text,async()=>{await request('auth/test-login',{method:'POST',body:{identity:id}});await loadIdentity();await loadRoots()})
        b.dataset.riLocalIdentity=id;actions.append(b)
      }
      box.append(sum,actions);identity.append(box)
    }
  }
  async function loadIdentity() {
    const version=++identityRevision
    if(legacy) {paintIdentity();return}
    try {const value=await request('session');if(version!==identityRevision)return
      session=value;paintIdentity()}
    catch {if(version!==identityRevision)return;session=null;paintIdentity(true)}
  }
  function form(parentId=null,afterSave=null) {
    const f=el('form',null,'ri-compose')
    const body=el('textarea');body.name='body';body.required=true;body.maxLength=2000
    body.placeholder=parentId?'补充你的看法或解法…':'分享你的使用体验、解题思路或需要更正的内容…'
    const group=el('div',null,'ri-fields'), category=el('select');category.name='category'
    for(const [value,label] of Object.entries(categories)) {const o=el('option',label);o.value=value;category.append(o)}
    category.value='feedback'
    const year=el('input');year.name='year';year.type='number';year.min='1900';year.max='2199';year.placeholder='例如 2027'
    const question=el('input');question.name='question';question.maxLength=32;question.placeholder='例如 第 17 题'
    group.append(field('类型',category),field('年份（可选）',year),field('题号（可选）',question))
    const submit=el('button',parentId?'发表回复':'发表留言','ri-primary');submit.type='submit';submit.dataset.riSubmit=''
    const bodyField=el('label',null,'ri-body-field'),bodyHeading=el('span',null,'ri-body-heading')
    const length=el('span','0 / 2000','ri-length')
    bodyHeading.append(el('strong',parentId?'回复留言':'写下你的留言'),length)
    bodyField.append(bodyHeading,body)
    const syncLength=()=>{length.textContent=body.value.length+' / 2000'}
    body.addEventListener('input',syncLength)
    const footer=el('div',null,'ri-form-footer');footer.append(group,submit)
    f.append(bodyField,footer)
    f.onsubmit=async e=>{
      e.preventDefault();if(submit.disabled||!logged())return
      if(!body.value.trim()){body.focus();return}
      submit.disabled=true
      try{
        const value={body:body.value.trim(),category:category.value}
        if(parentId)value.parentId=parentId
        if(year.value)value.year=Number(year.value)
        if(question.value.trim())value.question=question.value.trim()
        await mutate(route,'POST',value);f.reset();category.value='feedback';syncLength()
        tell(parentId?'回复已发表。':'留言已发表。')
        await I.refresh(slot,true)
        if(afterSave) await afterSave()
        else await loadRoots()
      } catch(e){inform(e)} finally{submit.disabled=false}
    }
    return f
  }
  function editor(node,c,afterChange) {
    const box=el('form',null,'ri-edit'), inp=el('textarea');inp.value=c.body;inp.name='editBody';inp.required=true;inp.maxLength=2000
    const save=el('button','保存修改','ri-primary');save.type='submit'
    const actions=el('div',null,'ri-editor-actions');actions.append(button('取消',()=>box.remove(),'ri-quiet'),save)
    const label=field('编辑留言',inp);label.className='ri-body-field'
    box.append(label,actions)
    box.onsubmit=async e=>{e.preventDefault();if(!inp.value.trim()||save.disabled)return;save.disabled=true
      try {await mutate(route+'/'+encodeURIComponent(c.id),'PATCH',{body:inp.value.trim()});tell('已保存修改。');await afterChange()}
      catch(e){inform(e)}finally{save.disabled=false}}
    node.append(box);inp.focus()
  }
  function displayComment(c,rootId,afterChange) {
    const node=el('article',null,'ri-comment');node.dataset.riCommentId=c.id
    node.dataset.status=c.status||'published'
    const content=el('div',null,'ri-comment-content')
    node.append(avatar(c.author),content)
    const meta=el('div',null,'ri-author'),author=el('div',null,'ri-author-label'),name=profile(c.author,'已删除的留言')
    const badges=el('span',null,'ri-badges')
    for(const [label,kind] of [[c.pinned?'置顶':'','accent'],[c.resolved?'已修正':'','resolved'],[c.status==='hidden'?'已隐藏':'','hidden']]) {
      if(label)badges.append(el('span',label,'ri-badge ri-badge-'+kind))
    }
    author.append(name)
    if(c.author?.isOwner===true)author.append(el('span','维护者','ri-badge ri-badge-accent'))
    if(testIdentity(c.author))author.append(el('span','本地测试身份','ri-test-badge'))
    author.append(badges);meta.append(author)
    const dates=new Date(c.createdAt)
    if(Number.isFinite(dates.getTime())) {
      const time=el('time',dates.toLocaleString('zh-CN',{hour12:false}),'ri-comment-time')
      time.dateTime=dates.toISOString();meta.append(time)
    }
    content.append(meta)
    const context=el('div',null,'ri-comment-context')
    if(categories[c.category] && c.status!=='deleted')context.append(el('span',categories[c.category],'ri-category'))
    for(const label of [c.year?c.year+' 年':null,c.question||null].filter(Boolean))context.append(el('span',label,'ri-question'))
    if(context.children.length)content.append(context)
    content.append(el('p',c.status==='deleted'?'此留言已删除。':c.body,'ri-comment-text'))
    if(c.version?.file) {
      const v=c.version,details=[v.file,v.date||null,v.assetId?'附件 #'+v.assetId:null,v.digest?'SHA-256 '+v.digest.slice(0,12):null].filter(Boolean)
      const version=el('div',null,'ri-version')
      version.append(icon('M7 3h7l4 4v14H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zm7 0v5h5M9 12h5m-5 4h5'),el('span',(v.digest||v.assetId?'留言时版本：':'留言时文件（未核验精确版次）：')+details.join(' · ')))
      if(v.digest)version.title=v.digest;content.append(version)
    }
    if(logged() && c.canModerate && Array.isArray(c.reportReasons) && c.reportReasons.length) {
      const review=el('details',null,'ri-review'),reasons=el('ul')
      review.append(el('summary','查看举报原因'))
      for(const text of c.reportReasons) if(typeof text==='string') reasons.append(el('li',text))
      review.append(reasons);content.append(review)
    }
    const actions=el('div',null,'ri-tools ri-comment-actions'), extra=el('div',null,'ri-extra'), replies=el('div',null,'ri-replies')
    content.append(actions,extra,replies)
    const endpoint=route+'/'+encodeURIComponent(c.id)
    const root=!c.parentId&&!rootId, parent=rootId||c.parentId||c.id
    async function revealReplies(){replies.replaceChildren();await renderPage(replies,parent,null,true)}
    const afterReply=async()=>{extra.replaceChildren();await afterChange()
      const rootNode=Array.from(list.querySelectorAll('[data-ri-comment-id]')).find(n=>String(n.dataset.riCommentId)===String(parent))
      const b=rootNode?.querySelector('[data-ri-show-replies]');if(b)b.click()}
    if(root && c.replyCount>0) {
      const b=button('查看 '+c.replyCount+' 条回复',async()=>{if(replies.children.length){replies.replaceChildren();b.setAttribute('aria-expanded','false')}
        else {await revealReplies();b.setAttribute('aria-expanded','true')}});b.dataset.riShowReplies='';b.setAttribute('aria-expanded','false');b.classList.add('ri-reply-toggle');actions.append(b)
    }
    if(logged() && c.status!=='deleted' && c.status!=='hidden') {
      if(root) actions.append(button('回复',()=>{extra.replaceChildren(form(parent,afterReply));extra.querySelector('textarea').focus()},'ri-reply-action'))
      if(c.canEdit) {
        actions.append(button('编辑',()=>{extra.replaceChildren();editor(extra,c,afterChange)}))
        actions.append(button('删除',()=>{extra.replaceChildren(el('span','确定删除自己的留言？'),button('确认删除',async()=>{await mutate(endpoint,'DELETE');await I.refresh(slot,true);await afterChange()}),button('取消',()=>extra.replaceChildren()))}))
      }
      if(!c.canEdit) actions.append(button('举报',()=>{
        extra.replaceChildren()
        const reason=el('input');reason.maxLength=160;reason.name='reason';reason.required=true
        const submit=button('提交举报',async()=>{if(!reason.value.trim()){reason.focus();return}
          await mutate(endpoint+'/report','POST',{reason:reason.value.trim()});extra.replaceChildren();tell('已提交给维护者。')})
        extra.append(field('举报原因',reason),submit,button('取消',()=>extra.replaceChildren()));reason.focus()
      }))
    }
    if(logged() && c.canModerate && c.reportCount>0) badges.append(el('span','被举报 '+c.reportCount+' 次','ri-badge ri-badge-hidden'))
    if(logged() && c.canModerate && c.status!=='deleted') {
      const mods=c.status==='hidden'?[['恢复显示','restore']]:[['隐藏','hide'],...(root?[[c.pinned?'取消置顶':'置顶',c.pinned?'unpin':'pin'],[c.resolved?'撤销已修正':'标为已修正',c.resolved?'unresolve':'resolve']]:[])]
      const admin=el('div',null,'ri-tools ri-admin-actions');admin.append(el('span','维护者操作','ri-admin-label'))
      for (const [label,action] of mods) admin.append(button(label,async()=>{await mutate(endpoint+'/moderate','POST',{action});await I.refresh(slot,true);await afterChange()}))
      content.insertBefore(admin,extra)
    }
    return node
  }
  async function renderPage(container,parentId=null,cursor=null,replace=false) {
    const qs=new URLSearchParams({limit:'15'})
    if(parentId)qs.set('parentId',parentId)
    else if(reported&&session?.user?.isOwner)qs.set('reported','1')
    if(cursor)qs.set('cursor',cursor)
    const payload=await request(route+'?'+qs)
    if(!Array.isArray(payload.comments))throw Error('invalid_response')
    if(!parentId && !cursor && !reported && Number.isSafeInteger(payload.total) && payload.total>=0) {
      count.textContent=payload.total.toLocaleString('zh-CN')+' 个主题';count.hidden=false
    }
    if(replace)container.replaceChildren()
    container.querySelector(':scope > [data-ri-next]')?.remove()
    const update=async()=>{if(parentId) await renderPage(container,parentId,null,true);else await loadRoots()}
    for(const c of payload.comments)container.append(displayComment(c,parentId,update))
    if(!cursor && !payload.comments.length) {
      if(parentId||reported)container.append(el('p',parentId?'暂无回复。':'目前没有被举报留言。','ri-list-note'))
      else {
        const empty=el('div',null,'ri-list-note ri-empty')
        empty.append(icon('M4 5h16v12h-5l-4 4v-4H4zM8 9h8m-8 4h6'),el('strong','还没有留言'),el('span','成为第一个分享使用反馈的人。'))
        container.append(empty)
      }
    }
    if(payload.nextCursor){const more=button('加载更多',()=>renderPage(container,parentId,payload.nextCursor));more.dataset.riNext='';container.append(more)}
  }
  async function loadRoots() {
    const rev=++rootsRevision
    listTitle.textContent=reported?'被举报留言':'全部留言'
    const block=el('div');list.replaceChildren(block);block.append(el('p','正在读取留言…','ri-list-note ri-loading'))
    try {await renderPage(block,null,null,true)}catch {
      if(rev!==rootsRevision)return
      block.replaceChildren(el('p','留言暂不可用，不影响下载。','ri-list-note'),button('重新加载留言',loadRoots))
    }
  }
  let observer=null
  async function start(){
    if(started)return
    started=true;observer?.disconnect()
    // Session failure never hides public comments.
    await loadIdentity();await loadRoots()
  }
  const checkHash=()=>{if(location.hash==='#resource-comments')start()}
  window.addEventListener('hashchange',checkHash)
  if(typeof IntersectionObserver==='function') {
    observer=new IntersectionObserver(entries=>{
      if(entries.some(entry=>entry.isIntersecting))start()
    },{rootMargin:'180px 0px'})
    observer.observe(panel)
  } else start()
  checkHash()
})()
