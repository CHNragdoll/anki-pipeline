/* A data-free shell. The server, not this script, enforces owner identity on every route. */
(() => {
'use strict';
const modules = [
 ['summary','总览','分析',['#project-summary','#overview','#activity'],'采样总览与累计下载'],
 ['atlas','运营图谱','分析',['#desktop-operations-atlas'],'按主题查看运营图表。依赖本机事件的分图可能缺少数据。'],
 ['models','模型','分析',['#star-impact','#desktop-intraday-downloads','#trend-models'],'基于归档的趋势估计；预测不是观测值。'],
 ['traffic','流量','流量与下载',['#popular-traffic','#traffic'],'浏览、克隆与来源；期间独立访客不能按日相加。'],
 ['websites','官网访问','流量与下载',['cloudflare','ga4','search-console'],'不同平台的访问指标单独展示，不相加。'],
 ['acquisition','搜索与下载','流量与下载',['search-console','ga4'],'各平台单独汇总。搜索曝光、访问与下载并非同一批用户，不能视为逐人漏斗。'],
 ['downloadSources','下载来源','流量与下载',['download-sources'],'下载入口产生的请求，不是人数、文件完整下载次数或 GitHub Release 计数。'],
 ['downloads','下载','流量与下载',['#download-history','#download-comparison','#download-files'],'查看各发行版本的 GitHub Release 统计，包含重复下载。'],
 ['downloadSlots','下载栏目','流量与下载',['#download-slots'],'对照同一栏目历代附件，缺失采样保留为空。'],
 ['stars','Star 趋势','Star 与仓库',['#stars','#star-roster'],'Star 观测值与基于采样的每日变化。'],
 ['reconciliation','净增核对','Star 与仓库',['reconciliation'],'上一份完整采集以来的新增与移除核对，并非自然日统计。看不到的中途变化不做推算。'],
 ['forks','Fork','Star 与仓库',['forks'],'归档采样的 Fork 总数，不是全量名单或逐日增减。缺失记录不按零计算。'],
 ['calendar','日历图','Star 与仓库',['#maintenance'],'默认分支提交按 UTC 统计，并非账号的全部活动。'],
 ['git','Git 记录','Star 与仓库',['git'],'归档中的默认分支每日提交数（UTC），并非完整提交历史。本机工作区、未提交改动不会上传。']
];
const names = {'cloudflare':'Cloudflare 流量','ga4':'GA4 访问与下载','search-console':'Google 搜索'};
const sourceNames = {website:'新官网',legacy:'旧 .github.io',readme:'主 README'};
const $ = id => document.getElementById(id);
const el = (tag,txt,cls) => {const n=document.createElement(tag); if(txt!=null)n.textContent=String(txt); if(cls)n.className=cls; return n;};
const btn = (txt,fn,cls) => {const b=el('button',txt,cls); b.type='button'; b.addEventListener('click',fn);return b;};
const num = n=>Number.isSafeInteger(n)&&n>=0?n.toLocaleString('zh-CN'):'—';
const stamp = s=>typeof s==='string'&&Number.isFinite(Date.parse(s))?new Intl.DateTimeFormat('zh-CN',{dateStyle:'short',timeStyle:'medium',timeZone:$('zone').value}).format(new Date(s)):'未知';
const byID=new Map(modules.map(m=>[m[0],m]));
let manifest=null, panel=null, revision=0, epoch=0, frame=null, frameLoaded=false, frameTimer=null, details=false, tab='', controller=null, hiddenNodes=[], cancelled=false, expiryTimer=null;
function selectBox(label,options,picked,fn) {
 const wrapper=el('label',label);const sel=el('select');for(const [value,title] of options){const o=el('option',title);o.value=value;sel.append(o)}sel.value=picked;sel.addEventListener('change',()=>fn(sel.value));wrapper.append(sel);return wrapper;
}
function message(title,detail){const n=el('div',null,'notice');n.append(el('strong',title));if(detail)n.append(el('p',detail));$('status').replaceChildren(n);}
function idle(){ $('status').replaceChildren(); }
function setLoading(label){message(label,'正在读取受保护的归档。');}
function buildNav(){
 let last;for(const [id,label,group] of modules){if(group!==last){$('modules').append(el('h2',group));last=group;}const a=el('a',label);a.href='#'+id;a.dataset.module=id;$('modules').append(a);}
}
function clearFrame(){clearTimeout(frameTimer);hiddenNodes=[];if(frame){frame.remove();frame=null;}frameLoaded=false;$('report-host').hidden=true;}
function clearPrivate(){clearTimeout(expiryTimer);controller?.abort();controller=null;manifest=null;$('owner-logout').hidden=true;revision++;epoch++;clearFrame();$('content').replaceChildren();$('asof').textContent='';}
async function json(key,signal){
 const r=await fetch('/api/v1/'+key,{credentials:'same-origin',cache:'no-store',redirect:'error',signal,headers:{Accept:'application/json'}});
 if(!r.ok){const e=new Error('HTTP');e.status=r.status;throw e;}
 if(!/application\/json/i.test(r.headers.get('Content-Type')||''))throw new Error('非 JSON 归档');
 return r.json();
}
function authExpired(){
 clearPrivate();message('需要维护者身份验证','请重新登录并刷新。本页已清除载入的报表。');
 const a=el('a','返回登录页');a.href='/';$('status').append(a);
}
function checkExpiry(){if(manifest?.authentication==='github'&&Date.now()>=manifest.sessionExpiresAt)authExpired();}
function errorView(e){
 if(e.status===401||e.status===403){authExpired();}
 else if(e.status===404)message('没有此项归档','该数据尚未接入或还没有采集记录；未知不等于零。');
 else {clearFrame(); message('本次读取未完成','网络、登录状态或归档格式不符合预期。请点击「刷新归档」重试。');}
}
async function begin(){
 clearPrivate();cancelled=false;const mine=epoch;const ac=new AbortController();controller=ac;const timer=setTimeout(()=>ac.abort(),25000);setLoading('正在读取归档目录');
 try{const m=await json('manifest',ac.signal);if(mine!==epoch)return;if(m.version!==1||!Array.isArray(m.available)||!m.available.every(x=>typeof x==='string')||typeof m.generatedAt!=='string'||!Number.isFinite(Date.parse(m.generatedAt)))throw Error('归档目录版本不符');if(m.authentication==='github'){
 if(!Number.isSafeInteger(m.sessionExpiresAt)||m.sessionExpiresAt<=Date.now()||m.sessionExpiresAt>Date.now()+3660000){authExpired();return;}
 expiryTimer=setTimeout(authExpired,m.sessionExpiresAt-Date.now());
 }manifest=m;$('owner-logout').hidden=m.authentication!=='github';await change();}
 catch(e){if(mine===epoch)errorView(e);}finally{clearTimeout(timer);}
}
function cardset(rows){
 const cards=el('div',null,'cards');for(const [title,value] of rows){const c=el('div');c.append(el('span',title),el('b',value));cards.append(c);}return cards;
}
function route(){const m=byID.get(location.hash.slice(1))||byID.get('summary');if(!panel||panel[0]!==m[0]){details=false;tab='';}return m;}
function conceal(n){if(!n)return;hiddenNodes.push([n,n.style.getPropertyValue('display'),n.style.getPropertyPriority('display')]);n.style.setProperty('display','none','important');}
function scopeChart(){
 if(!frameLoaded||!frame||!panel[3][0].startsWith('#')||(panel[0]==='summary'&&!details))return;
 clearTimeout(frameTimer);
 try{
  const w=frame.contentWindow,d=frame.contentDocument,main=d?.querySelector('main'),selected=panel[3].map(s=>d?.querySelector(s));
  if(!main||selected.some(n=>!n)||typeof w.setMetricsTimeZone!=='function')throw Error('图表模板不匹配');
  for(const [n,v,p] of hiddenNodes){if(v)n.style.setProperty('display',v,p);else n.style.removeProperty('display');}hiddenNodes=[];
  if(!d.getElementById('private-dashboard-style')){
   const style=d.createElement('style');style.id='private-dashboard-style';style.textContent='main {padding:0 20px 26px;} main section {padding:17px;margin:12px 0;} main > header,.summary-links,#metrics-timezone-control {display:none!important;} main > .pair {grid-template-columns:minmax(0,1fr);gap:12px;} #project-summary[data-owner-model] {border:0;background:transparent;padding:0;} #project-summary[data-owner-model] > .controls > div {display:none;} #project-summary[data-owner-model] > .controls > label {margin-left:auto;} main > footer {margin-top:16px;}';d.head.append(style);
  }
  for(const n of main.children)if(n.tagName!=='FOOTER'&&!selected.some(s=>n===s||n.contains(s)))conceal(n);
  const sum=d.getElementById('project-summary'),impact=d.getElementById('star-impact');sum?.toggleAttribute('data-owner-model',panel[0]==='models');
  if(panel[0]==='summary')conceal(impact);
  if(panel[0]==='models'&&sum){for(const n of sum.children)if(n!==impact&&!n.classList.contains('controls'))conceal(n);}
  $('report-host').hidden=false;
  w.setMetricsTimeZone($('zone').value); if(panel[0]==='atlas')w.setOperationsAtlasData?.({events:[],runs:[],commits:[]});
  // The report is trusted, served from this authenticated origin, and loaded once per refresh.
  const redraw={summary:['drawProjectSummary'],traffic:['drawTraffic','refreshStarRosterCharts'],downloads:['drawDownloads','drawDownloadRelease'],downloadSlots:['drawDownloadSlotTrend'],stars:['drawStars'],models:['drawModels','drawProjectSummary']};
  for(const key of redraw[panel[0]]||[])if(typeof w[key]==='function')w[key]();
  w.scrollTo(0,0);idle();
 }catch{clearFrame();message('图表没有准备好','受保护报表未加载、登录已过期或缺少当前模块。请刷新归档重试。');}
}
function openReport(){
 if(!manifest.available.includes('report')){message('没有图表归档','归档可能尚未生成。');return;}
 if(frameLoaded){scopeChart();return;}
 setLoading('正在加载详细图表');if(frame)return;
 const newFrame=el('iframe');frame=newFrame;frame.title='归档交互图表';frame.referrerPolicy='no-referrer';frame.setAttribute('sandbox','allow-scripts allow-same-origin');
 frame.addEventListener('load',()=>{if(frame!==newFrame)return;clearTimeout(frameTimer);frameLoaded=true;scopeChart();});
 frame.src='/report/';$('report-host').replaceChildren(frame);frameTimer=setTimeout(()=>{if(!frameLoaded&&frame===newFrame){clearFrame();if(panel?.[3][0].startsWith('#')&&(panel[0]!=='summary'||details))message('图表载入超时','请刷新归档重试。其他已归档模块可以单独打开。');}},90000);
}
function showSummary(){
 const s=manifest.summary||{},pairs=[['Star',s.stars],['Fork',s.forks],['PDF 下载',s.pdfDownloads],['Anki 下载',s.ankiDownloads]].filter(([,v])=>Number.isSafeInteger(v)&&v>=0);
 if(pairs.length)$('content').append(cardset(pairs.map(([k,v])=>[k,num(v)])));
 if(!manifest.available.includes('report')){message('没有详细图表归档','缺少的指标不会补零。');return;}
 if(details){openReport();return;}
 const box=el('div',null,'sheet');box.append(el('h2','详细图表'),el('p','按需读取完整图表；切换同一归档内的图表无需反复下载。','muted'));
 const size=Number.isSafeInteger(manifest.reportBytes)&&manifest.reportBytes>0?'（约 '+(manifest.reportBytes/1000000).toFixed(1)+' MB）':'';
 box.append(btn('打开详细图表'+size,()=>{details=true;change();},'primary'));$('content').append(box);
}
function table(columns,rows,host,filterLabel='筛选归档行'){
 const controls=el('div',null,'controls'),label=el('label',filterLabel),input=el('input');input.type='search';input.placeholder='输入关键词';label.append(input);controls.append(label);
 const box=el('div',null,'tablebox'),table=el('table'),thead=el('thead'),tr=el('tr'),body=el('tbody');for(const c of columns){const th=el('th',c.label);th.scope='col';tr.append(th);}thead.append(tr);table.append(thead,body);box.append(table);
 let page=0,filtered=rows;const pg=el('div',null,'paginator'),sum=el('span'),prev=btn('上一页',()=>{page--;draw();}),next=btn('下一页',()=>{page++;draw();});pg.append(sum,prev,next);host.append(controls,box,pg);
 const value=(row,key)=>row[key]==null?'—':String(row[key]);
 function draw(){const start=page*50;body.replaceChildren(...filtered.slice(start,start+50).map(row=>{const t=el('tr');for(const c of columns)t.append(el('td',value(row,c.key)));return t;}));sum.textContent=filtered.length?'共 '+num(filtered.length)+' 条 · '+(start+1)+'–'+Math.min(start+50,filtered.length):'没有匹配行';prev.disabled=page<=0;next.disabled=start+50>=filtered.length;}
 input.addEventListener('input',()=>{const q=input.value.toLocaleLowerCase().trim();filtered=q?rows.filter(r=>columns.some(c=>value(r,c.key).toLocaleLowerCase().includes(q))):rows;page=0;draw();});draw();
}
function isMap(v){return v!==null&&typeof v==='object'&&!Array.isArray(v);}
function curated(data){
 if(!isMap(data)||data.version!==1||!Array.isArray(data.columns)||!data.columns.length||!Array.isArray(data.rows)||data.columns.some(c=>!isMap(c)||typeof c.key!=='string'||!c.key.length||typeof c.label!=='string')||data.rows.some(r=>!isMap(r)||data.columns.some(c=>Object.hasOwn(r,c.key)&&r[c.key]!=null&&!['number','string','boolean'].includes(typeof r[c.key]))))throw Error('无效汇总');
 if(data.generatedAt)$('content').append(el('p','此报表时间：'+stamp(data.generatedAt),'stamp'));
 if(!data.rows.length){message('归档中没有记录','该来源已接入，但此归档未返回可展示的明细。');return;}
 table(data.columns,data.rows,$('content'));
}
function validDay(s){if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return false;const n=Date.parse(s+'T00:00:00Z');return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===s;}
function sources(data){
 if(!isMap(data)||data.version!==1||!validDay(data.start)||!validDay(data.end)||data.end<data.start||!Array.isArray(data.rows)||data.rows.some(r=>!isMap(r)||!validDay(r.day)||r.day<data.start||r.day>data.end||!Object.hasOwn(sourceNames,r.source)||!Number.isSafeInteger(r.requests)||r.requests<0||['asset','release','subject','coverage'].some(k=>typeof r[k]!=='string')))throw Error('来源报表格式不符');
 const rows=data.rows.map(r=>({...r,format:r.asset.includes('.')?r.asset.split('.').pop().toUpperCase():'其他'})),f={days:'7',subject:'',format:'',coverage:'',release:''};
 $('content').append(el('p','采集：'+stamp(data.collectedAt)+' · 归档覆盖 '+data.start+' 至 '+data.end+'（北京时间）','stamp'));
 const bar=el('div',null,'controls'),out=el('div');$('content').append(bar,out);
 bar.append(selectBox('日期范围',[['1','最后 1 天'],['7','最后 7 天'],['30','最后 30 天']],'7',v=>{f.days=v;draw();}));
 for(const [key,title] of [['subject','科目'],['coverage','版次'],['format','格式'],['release','发行页']]){
  const vals=[...new Set(rows.map(x=>x[key]).filter(Boolean))].sort();
  bar.append(selectBox(title,[['','全部'],...vals.map(v=>[v,v])],'',v=>{f[key]=v;draw();}));
 }
 function draw(){
  const lower=new Date(Date.parse(data.end+'T00:00:00Z')-(Number(f.days)-1)*86400000).toISOString().slice(0,10);
  const show=rows.filter(r=>r.day>=lower&&['subject','coverage','format','release'].every(k=>!f[k]||f[k]===r[k])).sort((a,b)=>b.day.localeCompare(a.day)||b.requests-a.requests||a.asset.localeCompare(b.asset));
  const counts=Object.fromEntries(Object.keys(sourceNames).map(k=>[k,0]));for(const r of show)counts[r.source]+=r.requests;const total=Object.values(counts).reduce((a,b)=>a+b,0);
  out.replaceChildren(el('h2','已归因 '+num(total)+' 次'));const split=el('div',null,'split');out.append(split);
  for(const [k,n] of Object.entries(sourceNames)){const box=el('div'),count=counts[k],meter=el('progress');meter.max=100;meter.value=total?100*count/total:0;meter.setAttribute('aria-label',n+'占比');box.append(el('span',n),el('b',num(count)),meter,el('small',total?(count/total*100).toFixed(1)+'%':'无占比'));split.append(box);}
  if(!show.length){out.append(el('p','此归档范围和筛选条件没有已记录请求。未知来源与历史下载不包含在内。','muted'));return;}
  table([{key:'day',label:'日期'},{key:'label',label:'入口'},{key:'subject',label:'科目'},{key:'coverage',label:'版次'},{key:'asset',label:'附件'},{key:'requests',label:'请求数'}],show.map(r=>({...r,label:sourceNames[r.source]})),out,'查找日期或文件');
 }draw();
}
async function change(){
 const rev=++revision;panel=route();
 for(const a of $('modules').querySelectorAll('a')){if(a.dataset.module===panel[0])a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}
 $('panel-title').textContent=panel[1];$('hint').textContent=panel[4];$('content').replaceChildren();$('report-host').hidden=true;idle();if(!manifest){message('尚未载入归档目录','请刷新并确认维护者登录。');return;}
 $('asof').textContent='归档更新：'+stamp(manifest.generatedAt)+' · '+($('zone').value==='UTC'?'UTC':'北京时间');
 if(panel[0]==='summary'){showSummary();return;}
 if(panel[3][0].startsWith('#')){openReport();return;}
 controller?.abort();const ac=new AbortController();controller=ac;
 if(!panel[3].includes(tab))tab=panel[3].find(key=>manifest.available.includes(key))||panel[3][0];
 if(panel[3].length>1){const tabs=el('div',null,'tabs');for(const k of panel[3]){const b=btn(names[k],()=>{tab=k;change();});b.setAttribute('aria-pressed',String(k===tab));tabs.append(b);}$('content').append(tabs);}
 if(!manifest.available.includes(tab)){message('暂无可读取的归档','这项报表尚未接入，或未取得对应数据。不会从其他入口猜测。');return;}
 setLoading('正在加载'+panel[1]);const timer=setTimeout(()=>ac.abort(),25000);
 try{const data=await json(tab,ac.signal);if(rev!==revision)return;idle();if(tab==='download-sources')sources(data);else curated(data);}
 catch(e){if(rev===revision)errorView(e);}finally{clearTimeout(timer);}
}
buildNav();$('zone').addEventListener('change',()=>{if(manifest)change();});$('refresh').addEventListener('click',begin);
$('owner-logout').addEventListener('click',async()=>{clearPrivate();try{const r=await fetch('/auth/logout',{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'same-origin'});if(!r.ok)throw Error('logout');location.replace('/');}catch{message('退出未确认','请重新加载后再退出；当前报表已经清除。');}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkExpiry();});
window.addEventListener('hashchange',()=>{if(manifest)change();});window.addEventListener('pagehide',()=>{cancelled=true;clearPrivate();});window.addEventListener('pageshow',e=>{if(e.persisted&&cancelled)begin();});
begin();
})();