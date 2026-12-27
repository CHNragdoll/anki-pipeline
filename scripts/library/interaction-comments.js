/* Per-download-block discussion. Text from the API is always inserted as text. */
(() => {
  'use strict'
  const I=window.ResourceInteractions, panel=document.getElementById('resource-comments')
  if(!I||!panel) return
  const {el,request,legacy,local}=I, slot=panel.dataset.slot
  const route='comments/'+encodeURIComponent(slot), host=panel.querySelector('[data-ri-comments]')
  const status=el('p','','ri-status'), identity=el('div',null,'ri-identity'), compose=el('div'), list=el('div')
  status.setAttribute('role','status');status.setAttribute('aria-live','polite')
  host.append(identity,compose,status,list)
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
    status.textContent=messages[e?.message]||'操作未完成，请稍后重试。'
  }
  const mutate=(url,method,body)=>request(url,{method,body,token:session?.csrfToken})
  const link=(name,url)=>{const a=el('a',name,'ri-login');a.href=url;return a}
  const field=(name,node)=>{const l=el('label',name);l.append(node);return l}
  const logged=()=>!!session?.authenticated && !legacy
  const loginLink=()=>link('用 GitHub 登录','/api/interactions/auth/login?return='+encodeURIComponent(location.pathname+location.search+'#resource-comments'))
  function paintIdentity(failed=false) {
    identity.replaceChildren();compose.replaceChildren()
    if(legacy) {
      identity.append(el('p','这里可以阅读留言；点赞、发言请到新官网。'),link('在新官网打开此页',I.returnUrl()))
      return
    }
    if(failed) {identity.append(el('span','登录状态暂不可用。 '),button('重试',loadIdentity));return}
    const actions=el('div',null,'ri-tools')
    if(logged()) {
      const name=String(session.user?.login||'')
      actions.append(el('strong',(session.testAuthEnabled && /^(reader[12]|owner|local[-_]|test[-_])/i.test(name)?'本地测试身份：':'当前身份：')+name+(session.user?.isOwner?' · 管理员':'')),
        button('退出',async()=>{await mutate('auth/logout','POST',{});await loadIdentity();await loadRoots()}))
      compose.append(form())
    } else if(session?.loginAvailable) actions.append(el('span','所有人都可阅读。登录后可留言或回复。'),loginLink())
    else actions.append(el('span','所有人都可阅读。此环境尚未启用 GitHub 登录。'))
    if(session?.user?.isOwner) {
      const reports=button(reported?'返回全部留言':'查看被举报留言',async()=>{reported=!reported;paintIdentity();await loadRoots()})
      reports.setAttribute('aria-pressed',String(reported));actions.append(reports)
    } else reported=false
    identity.append(actions)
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
    body.placeholder=parentId?'写下你的回复…':'例如：这份资料哪一页需要更正？'
    const group=el('div',null,'ri-fields'), category=el('select');category.name='category'
    for(const [value,label] of Object.entries(categories)) {const o=el('option',label);o.value=value;category.append(o)}
    category.value='feedback'
    const year=el('input');year.name='year';year.type='number';year.min='1900';year.max='2199';year.placeholder='例如 2027'
    const question=el('input');question.name='question';question.maxLength=32;question.placeholder='例如 第 17 题'
    group.append(field('类型',category),field('年份（可选）',year),field('题号（可选）',question))
    const submit=el('button',parentId?'发表回复':'发表留言','ri-primary');submit.type='submit';submit.dataset.riSubmit=''
    f.append(field(parentId?'回复内容':'写留言',body),group,submit)
    f.onsubmit=async e=>{
      e.preventDefault();if(submit.disabled||!logged())return
      if(!body.value.trim()){body.focus();return}
      submit.disabled=true
      try{
        const value={body:body.value.trim(),category:category.value}
        if(parentId)value.parentId=parentId
        if(year.value)value.year=Number(year.value)
        if(question.value.trim())value.question=question.value.trim()
        await mutate(route,'POST',value);f.reset();category.value='feedback'
        status.textContent=parentId?'回复已发表。':'留言已发表。'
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
    box.append(field('编辑留言',inp),save,button('取消',()=>box.remove()))
    box.onsubmit=async e=>{e.preventDefault();if(!inp.value.trim()||save.disabled)return;save.disabled=true
      try {await mutate(route+'/'+encodeURIComponent(c.id),'PATCH',{body:inp.value.trim()});status.textContent='已保存修改。';await afterChange()}
      catch(e){inform(e)}finally{save.disabled=false}}
    node.append(box);inp.focus()
  }
  function displayComment(c,rootId,afterChange) {
    const node=el('article');node.dataset.riCommentId=c.id
    const meta=el('div',null,'ri-meta'), name=el('strong',c.author?.login||'已删除的留言')
    const badges=[c.pinned?'置顶':'',c.resolved?'已修正':'',c.status==='hidden'?'已隐藏':''].filter(Boolean)
    meta.append(name,el('span',badges.join(' · '),'ri-badges'));node.append(meta)
    const dates=new Date(c.createdAt)
    const details=[Number.isFinite(dates.getTime())?dates.toLocaleString('zh-CN',{hour12:false}):null,categories[c.category],c.year?c.year+' 年':null,c.question||null].filter(Boolean)
    if(details.length)node.append(el('div',details.join(' · '),'ri-meta'))
    if(c.version?.file) {
      const v=c.version,details=[v.file,v.date||null,v.assetId?'附件 #'+v.assetId:null,v.digest?'SHA-256 '+v.digest.slice(0,12):null].filter(Boolean)
      const version=el('div',(v.digest||v.assetId?'留言时版本：':'留言时文件（未核验精确版次）：')+details.join(' · '),'ri-meta')
      if(v.digest)version.title=v.digest;node.append(version)
    }
    node.append(el('p',c.status==='deleted'?'此留言已删除。':c.body,'ri-comment-text'))
    if(logged() && c.canModerate && Array.isArray(c.reportReasons) && c.reportReasons.length) {
      const review=el('details'),reasons=el('ul')
      review.append(el('summary','查看举报原因'))
      for(const text of c.reportReasons) if(typeof text==='string') reasons.append(el('li',text))
      review.append(reasons);node.append(review)
    }
    const actions=el('div',null,'ri-tools'), extra=el('div'), replies=el('div',null,'ri-replies')
    node.append(actions,extra,replies)
    const endpoint=route+'/'+encodeURIComponent(c.id)
    const root=!c.parentId&&!rootId, parent=rootId||c.parentId||c.id
    async function revealReplies(){replies.replaceChildren();await renderPage(replies,parent,null,true)}
    const afterReply=async()=>{extra.replaceChildren();await afterChange()
      const rootNode=Array.from(list.querySelectorAll('[data-ri-comment-id]')).find(n=>String(n.dataset.riCommentId)===String(parent))
      const b=rootNode?.querySelector('[data-ri-show-replies]');if(b)b.click()}
    if(root && c.replyCount>0) {
      const b=button('查看 '+c.replyCount+' 条回复',async()=>{if(replies.children.length){replies.replaceChildren();b.setAttribute('aria-expanded','false')}
        else {await revealReplies();b.setAttribute('aria-expanded','true')}});b.dataset.riShowReplies='';b.setAttribute('aria-expanded','false');actions.append(b)
    }
    if(logged() && c.status!=='deleted' && c.status!=='hidden') {
      if(root) actions.append(button('回复',()=>{extra.replaceChildren(form(parent,afterReply));extra.querySelector('textarea').focus()}))
      if(c.canEdit) {
        actions.append(button('编辑',()=>{extra.replaceChildren();editor(extra,c,afterChange)}))
        actions.append(button('删除',()=>{extra.replaceChildren(el('span','确定删除自己的留言？'),button('确认删除',async()=>{await mutate(endpoint,'DELETE');await I.refresh(slot,true);await afterChange()}),button('取消',()=>extra.replaceChildren()))}))
      }
      if(!c.canEdit) actions.append(button('举报',()=>{
        extra.replaceChildren()
        const reason=el('input');reason.maxLength=160;reason.name='reason';reason.required=true
        const submit=button('提交举报',async()=>{if(!reason.value.trim()){reason.focus();return}
          await mutate(endpoint+'/report','POST',{reason:reason.value.trim()});extra.replaceChildren();status.textContent='已提交给维护者。'})
        extra.append(field('举报原因',reason),submit,button('取消',()=>extra.replaceChildren()));reason.focus()
      }))
    }
    if(logged() && c.canModerate && c.reportCount>0) meta.append(el('span','被举报 '+c.reportCount+' 次','ri-badges'))
    if(logged() && c.canModerate && c.status!=='deleted') {
      const mods=c.status==='hidden'?[['恢复显示','restore']]:[['隐藏','hide'],...(root?[[c.pinned?'取消置顶':'置顶',c.pinned?'unpin':'pin'],[c.resolved?'撤销已修正':'标为已修正',c.resolved?'unresolve':'resolve']]:[])]
      for (const [label,action] of mods) actions.append(button(label,async()=>{await mutate(endpoint+'/moderate','POST',{action});await I.refresh(slot,true);await afterChange()}))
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
    if(replace)container.replaceChildren()
    container.querySelector(':scope > [data-ri-next]')?.remove()
    const update=async()=>{if(parentId) await renderPage(container,parentId,null,true);else await loadRoots()}
    for(const c of payload.comments)container.append(displayComment(c,parentId,update))
    if(!cursor && !payload.comments.length)container.append(el('p',parentId?'暂无回复。':reported?'目前没有被举报留言。':'还没有留言。你可以第一个留下使用反馈。','ri-list-note'))
    if(payload.nextCursor){const more=button('加载更多',()=>renderPage(container,parentId,payload.nextCursor));more.dataset.riNext='';container.append(more)}
  }
  async function loadRoots() {
    const rev=++rootsRevision
    const block=el('div');list.replaceChildren(block);block.append(el('p','正在读取留言…','ri-list-note'))
    try {await renderPage(block,null,null,true)}catch {
      if(rev!==rootsRevision)return
      block.replaceChildren(el('p','留言暂不可用，不影响下载。','ri-list-note'),button('重新加载留言',loadRoots))
    }
  }
  async function start(){
    if(started||!panel.open)return;started=true
    // Session failure never hides public comments.
    await loadIdentity();await loadRoots()
  }
  panel.addEventListener('toggle',start)
  const checkHash=()=>{if(location.hash==='#resource-comments'){panel.open=true;start()}}
  window.addEventListener('hashchange',checkHash);checkHash();start()
})()
