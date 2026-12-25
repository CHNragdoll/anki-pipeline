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
 ['reconciliation','净增核对','Star 与仓库',['reconciliation'],'按归档保存的每次采样及核对记录查看净变化。未观察到的中途变化不做推算。'],
 ['forks','Fork','Star 与仓库',['forks'],'查看已保存的 Fork 总数及可核验的名单变化，按来源分别展示。缺失记录不按零计算。'],
 ['calendar','日历图','Star 与仓库',['#maintenance'],'默认分支提交按 UTC 统计，并非账号的全部活动。'],
 ['git','Git 记录','Star 与仓库',['git'],'查看默认分支采样及已归档提交历史。本机工作区、未提交改动不会上传。']
];
const names = {'cloudflare':'Cloudflare 流量','ga4':'GA4 访问与下载','search-console':'Google 搜索'};
const sourceNames = {website:'新官网',legacy:'旧 .github.io',readme:'主 README'};
const $ = id => document.getElementById(id);
const el = (tag,txt,cls) => {const n=document.createElement(tag); if(txt!=null)n.textContent=String(txt); if(cls)n.className=cls; return n;};
const btn = (txt,fn,cls) => {const b=el('button',txt,cls); b.type='button'; b.addEventListener('click',fn);return b;};
const num = n=>Number.isSafeInteger(n)&&n>=0?n.toLocaleString('zh-CN'):'—';
const stamp = s=>typeof s==='string'&&Number.isFinite(Date.parse(s))?new Intl.DateTimeFormat('zh-CN',{dateStyle:'short',timeStyle:'medium',timeZone:$('zone').value}).format(new Date(s)):'未知';
const byID=new Map(modules.map(m=>[m[0],m]));
byID.set('activity',['activity','日志','维护工具',['activity'],'仅查看已保存的本机应用与后台采集日志分类；无原始消息、凭据或本机路径。']);
let manifest=null, panel=null, revision=0, epoch=0, frame=null, frameLoaded=false, frameTimer=null, details=false, tab='', controller=null, hiddenNodes=[], cancelled=false, expiryTimer=null,chartController=null,chartContext=null,chartState='idle',sourceState=null;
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
function clearPrivate(){clearTimeout(expiryTimer);chartController?.abort();chartController=null;chartContext=null;chartState='idle';sourceState=null;controller?.abort();controller=null;manifest=null;$('owner-logout').hidden=true;revision++;epoch++;clearFrame();$('content').replaceChildren();$('asof').textContent='';}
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
function needsChartContext(){return ['atlas','summary','models','stars'].includes(panel?.[0]);}
function chartContextNote(){if(!needsChartContext()||panel?.[0]==='summary'&&!details)return;let note=$('chart-context-note');if(!note){note=el('p',null,'coverage-note');note.id='chart-context-note';$('content').append(note);}
 if(chartState==='loading'){note.textContent='正在读取额外历史采样。';return;}
 if(chartState==='error'){note.textContent='额外历史采样暂未读取成功；保留原归档图表，未知不代表零。';return;}
 if(!chartContext){note.textContent='额外的名单/运行/提交历史未接入；原归档图表仍可查看，未取得的项目不是零。';return;}
 const bits=[];if(panel[0]==='atlas'){for(const [key,name] of [['events','加星时间'],['runs','运行'],['commits','提交']])bits.push(name+'：'+(Array.isArray(chartContext.atlas?.[key])?num(chartContext.atlas[key].length)+' 条已保存':'未取得'));}
 if(['summary','stars','models','atlas'].includes(panel[0]))bits.push('名单日界核对：'+(chartContext.starRoster?.counts?num(Object.keys(chartContext.starRoster.counts).length)+' 条已核对':'未取得')+'，名单历史采样：'+(Array.isArray(chartContext.starRoster?.starSamples)?num(chartContext.starRoster.starSamples.length)+' 条已保存':'未取得'));
 note.textContent=bits.join(' · ')+'。未取得的历史不补零。';
}
function checkChartContext(data){
 const arr=(x,ok)=>Array.isArray(x)&&x.length<=200000&&x.every(ok);const time=x=>Number.isFinite(x)&&x>0&&x<8.64e15;const count=x=>Number.isSafeInteger(x)&&x>=0;
 if(!isMap(data)||data.version!==1||!validISO(data.generatedAt)||!data.atlas&&!data.starRoster)throw Error('无效图表上下文');
 const a=data.atlas;if(a!=null&&(!isMap(a)||a.events!=null&&!arr(a.events,time)||a.runs!=null&&!arr(a.runs,r=>isMap(r)&&time(r.time)&&typeof r.event==='string'&&typeof r.outcome==='string'&&Number.isFinite(r.duration)&&r.duration>=0)||a.commits!=null&&!arr(a.commits,r=>isMap(r)&&time(r.time)&&typeof r.bot==='boolean')))throw Error('无效图谱历史');
 const r=data.starRoster;if(r!=null&&(!isMap(r)||r.starSamples!=null&&!arr(r.starSamples,s=>isMap(s)&&time(s.time)&&count(s.count))||r.counts!=null&&(!isMap(r.counts)||Object.entries(r.counts).some(([d,c])=>!validDay(d)||!isMap(c)||!count(c.sampleCount)||!count(c.settledCount)||!time(c.sampleTime)))))throw Error('无效名单历史');return data;
}
async function ensureChartContext(){if(chartState!=='idle')return;if(!manifest?.available.includes('chart-context')){chartState='missing';return;}
 const mine=epoch,ac=new AbortController();chartController=ac;chartState='loading';const timer=setTimeout(()=>ac.abort(),25000);
 try{const data=checkChartContext(await json('chart-context',ac.signal));if(mine!==epoch)return;chartContext=data;chartState='ready';if(frameLoaded&&needsChartContext())scopeChart();}
 catch(e){if(mine!==epoch)return;if(e.status===401||e.status===403){authExpired();return;}chartState=e.status===404?'missing':'error';}
 finally{clearTimeout(timer);if(mine===epoch){chartController=null;chartContextNote();}}
}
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
  if(chartContext?.starRoster&&['summary','models','stars','atlas'].includes(panel[0]))w.setStarRosterBoundaryCounts?.(chartContext.starRoster.counts||{},false,chartContext.starRoster.starSamples||[]);
  w.setMetricsTimeZone($('zone').value);
  if(panel[0]==='atlas')w.setOperationsAtlasData?.({events:chartContext?.atlas?.events||[],runs:chartContext?.atlas?.runs||[],commits:chartContext?.atlas?.commits||[]});
  chartContextNote();
  // The report is trusted, served from this authenticated origin, and loaded once per refresh.
  const redraw={summary:['drawProjectSummary'],traffic:['drawTraffic','refreshStarRosterCharts'],downloads:['drawDownloads','drawDownloadRelease'],downloadSlots:['drawDownloadSlotTrend'],stars:['drawStars'],models:['drawModels','drawProjectSummary']};
  for(const key of redraw[panel[0]]||[])if(typeof w[key]==='function')w[key]();
  w.scrollTo(0,0);idle();
 }catch{clearFrame();message('图表没有准备好','受保护报表未加载、登录已过期或缺少当前模块。请刷新归档重试。');}
}
function openReport(){
 if(!manifest.available.includes('report')){message('没有图表归档','归档可能尚未生成。');return;}
 if(needsChartContext()){ensureChartContext();chartContextNote();}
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
function validColumns(columns){return Array.isArray(columns)&&columns.length>0&&columns.length<=80&&columns.every(c=>isMap(c)&&typeof c.key==='string'&&c.key.length>0&&typeof c.label==='string')&&new Set(columns.map(c=>c.key)).size===columns.length;}
function validRows(columns,rows){return Array.isArray(rows)&&rows.length<=200000&&rows.every(r=>isMap(r)&&columns.every(c=>!Object.hasOwn(r,c.key)||r[c.key]==null||typeof r[c.key]==='string'||typeof r[c.key]==='boolean'||Number.isFinite(r[c.key])));}
function validISO(v){return typeof v==='string'&&/T.*(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v));}
function validZone(v){try{return typeof v==='string'&&v.length<100&&Boolean(new Intl.DateTimeFormat('en',{timeZone:v}).resolvedOptions().timeZone);}catch{return false;}}
const dayFormatters=new Map();
function localDay(v,zone){if(validDay(v))return v;if(!validISO(v))return '';if(!dayFormatters.has(zone))dayFormatters.set(zone,new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}));const f=dayFormatters.get(zone).formatToParts(new Date(v));const get=k=>f.find(p=>p.type===k)?.value;return get('year')+'-'+get('month')+'-'+get('day');}
function dateBefore(day,n){return new Date(Date.parse(day+'T00:00:00Z')-n*86400000).toISOString().slice(0,10);}
function v2Table(t){return isMap(t)&&typeof t.id==='string'&&t.id.length>0&&t.id.length<=100&&typeof t.label==='string'&&validZone(t.timeZone)&&validColumns(t.columns)&&validRows(t.columns,t.rows)&&(t.coverage===null||isMap(t.coverage)&&(validDay(t.coverage.start)||validISO(t.coverage.start))&&(validDay(t.coverage.end)||validISO(t.coverage.end))&&localDay(t.coverage.start,t.timeZone)<=localDay(t.coverage.end,t.timeZone)&&typeof t.coverage.complete==='boolean'&&typeof t.coverage.note==='string')&&t.rows.every(r=>(r.day==null||validDay(r.day))&&(r.at==null||validISO(r.at)));}
const trendMetrics=new Set(['total','net','observed','difference','added','removed','stars','forks','count','clicks','impressions','ctr','position','requests','visits','pageViews','uniqueVisitors','bytes','cachedRequests','cachedBytes','downloadClicks','views','visitors','sessions','commits','merges','changedFiles','additions','deletions','duration','successful','failed']);
function trendChart(t,rows,host,metric){
 const col=t.columns.find(c=>c.key===metric);if(!col)return;
 const at=rows.some(r=>validISO(r.at));const points=rows.filter(r=>Number.isFinite(r[metric])).map(r=>({x:at?Date.parse(r.at):Date.parse(r.day+'T00:00:00Z'),y:r[metric],label:at?r.at:r.day})).filter(p=>Number.isFinite(p.x)).sort((a,b)=>a.x-b.x);
 if(!points.length){host.append(el('p','没有可画的实测值，未知值不补零。','muted'));return;}
 if(new Set(points.map(p=>p.x)).size!==points.length){host.append(el('p','同一个采样时刻有多条记录。请先筛选维度；不会将不同来源或分组相加。','muted'));return;}
 if(points.length>2500){host.append(el('p','当前筛选超过 2,500 个图点。请缩小图表日期范围；下方完整分页不截断。','muted'));return;}
 const svg=(tag,attrs,text)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs||{}))n.setAttribute(k,String(v));if(text!=null)n.textContent=String(text);return n;};
 const wrap=el('div',null,'history-chart'),graphic=svg('svg',{viewBox:'0 0 800 235',role:'img','aria-label':col.label+' · 实测样本'});const l=70,r=780,top=18,bottom=192,minX=points[0].x,maxX=points.at(-1).x;
 let minY=Math.min(0,...points.map(p=>p.y)),maxY=Math.max(0,...points.map(p=>p.y));if(minY===maxY)maxY=minY+1;
 const x=p=>maxX===minX?(l+r)/2:l+(p.x-minX)/(maxX-minX)*(r-l),y=v=>bottom-(v-minY)/(maxY-minY)*(bottom-top);const fmt=v=>new Intl.NumberFormat('zh-CN',{maximumFractionDigits:3,notation:Math.abs(v)>=1000000?'compact':'standard'}).format(v);
 for(let i=0;i<4;i++){const v=minY+(maxY-minY)*i/3,yy=y(v);graphic.append(svg('line',{x1:l,y1:yy,x2:r,y2:yy,class:'history-grid'}),svg('text',{x:l-8,y:yy+4,'text-anchor':'end'},fmt(v)));}
 if(minY<0&&maxY>0)graphic.append(svg('line',{x1:l,y1:y(0),x2:r,y2:y(0),class:'history-zero'}));
 if(!at){let run=[];const flush=()=>{if(run.length>1)graphic.append(svg('polyline',{points:run.map(p=>x(p)+','+y(p.y)).join(' '),class:'history-series'}));run=[];};for(const p of points){if(run.length&&p.x-run.at(-1).x!==86400000)flush();run.push(p);}flush();}
 const readout=el('p','实测 '+num(points.length)+' 个点；'+(at?'不规则时间采样，仅绘制各采样点，不补齐区间。':'缺失日期断开，不补零。'),'stamp');for(const p of points){const dot=svg('circle',{cx:x(p),cy:y(p.y),r:points.length>200?2:3.2,class:'history-point',tabindex:points.length>250?-1:0,'aria-label':p.label+' · '+col.label+' '+fmt(p.y)});dot.append(svg('title',{},p.label+' · '+fmt(p.y)));dot.addEventListener('focus',()=>{readout.textContent=p.label+' · '+col.label+' '+fmt(p.y);});dot.addEventListener('pointerenter',()=>{readout.textContent=p.label+' · '+col.label+' '+fmt(p.y);});graphic.append(dot);}
 graphic.append(svg('text',{x:l,y:224},localDay(points[0].label,t.timeZone)),svg('text',{x:r,y:224,'text-anchor':'end'},localDay(points.at(-1).label,t.timeZone)));wrap.append(graphic,readout);host.append(wrap);
}
function showHistoryTable(t,host){
 const entries=t.rows.map(r=>({r,day:r.day||localDay(r.at,t.timeZone),time:Date.parse(r.at)||0})).sort((a,b)=>b.day.localeCompare(a.day)||b.time-a.time);const dates=entries.map(e=>e.day).filter(Boolean);const min=dates.at(-1),max=dates[0];let dateStart='',dateEnd='',metric='',filters={};
 const coverage=t.coverage;host.append(el('p','日期口径：'+t.timeZone+(coverage?' · 归档覆盖 '+coverage.start+' 至 '+coverage.end+(coverage.complete?' · 已标记完整':' · 部分采集'):' · 归档覆盖未知'),'stamp'));
 if(coverage?.note)host.append(el('p',coverage.note,'coverage-note'));
 if(!t.rows.length){host.append(el('p','这张表尚无已保存的记录；空表不代表零。','notice'));return;}
 const toolbar=el('div',null,'controls history-controls'),output=el('div');host.append(toolbar,output);let fromInput,toInput,preset;
 if(min&&max){
  const dateField=(title)=>{const wrapper=el('label',title),input=el('input');input.type='date';input.min=min;input.max=max;wrapper.append(input);toolbar.append(wrapper);return input;};
  const range=selectBox('日期范围',[['all','全部历史'],['7','最近 7 天'],['30','最近 30 天'],['90','最近 90 天'],['custom','自定义']],'all',v=>{if(v==='all'){dateStart='';dateEnd='';}else if(v!=='custom'){dateStart=dateBefore(max,Number(v)-1);if(dateStart<min)dateStart=min;dateEnd=max;}else{dateStart=fromInput.value||min;dateEnd=toInput.value||max;}fromInput.value=dateStart;toInput.value=dateEnd;draw();});preset=range.querySelector('select');toolbar.append(range);fromInput=dateField('开始日期');toInput=dateField('结束日期');const custom=()=>{preset.value='custom';dateStart=fromInput.value;dateEnd=toInput.value;draw();};fromInput.addEventListener('change',custom);toInput.addEventListener('change',custom);
 }
 const dimensions=['site','property','branch','source','event','outcome','status','kind','action','scope','phase','origin','page','query','slot','subject','type','period','category','format','release','account','login'];
 for(const key of dimensions){const column=t.columns.find(c=>c.key===key);if(!column)continue;const values=[...new Set(t.rows.map(r=>r[key]).filter(v=>typeof v==='string'&&v.length>0))].sort();if(values.length<2||values.length>80)continue;toolbar.append(selectBox(column.label,[['','全部'],...values.map(v=>[v,v])],'',v=>{filters[key]=v;draw();}));}
 const availableMetrics=t.columns.filter(c=>trendMetrics.has(c.key)&&t.rows.some(r=>Number.isFinite(r[c.key])));if(min&&max&&availableMetrics.length){metric=availableMetrics[0].key;toolbar.append(selectBox('图表指标',[['','不显示图表'],...availableMetrics.map(c=>[c.key,c.label])],metric,v=>{metric=v;draw();}));}
 function draw(){const active=Object.entries(filters).filter(([,v])=>v);const show=entries.filter(({r,day:d})=>(!dateStart||d&&d>=dateStart)&&(!dateEnd||d&&d<=dateEnd)&&active.every(([k,v])=>r[k]===v)).map(e=>e.r);output.replaceChildren();if(dateStart&&dateEnd&&dateStart>dateEnd){output.append(el('p','开始日期晚于结束日期。','notice'));return;}output.append(el('p','已保存 '+num(t.rows.length)+' 条 · 当前筛选 '+num(show.length)+' 条','history-count'));if(metric)trendChart(t,show,output,metric);if(!show.length)output.append(el('p','没有符合筛选条件的记录。','muted'));else table(t.columns,show,output);}
 draw();
}
function curated(data){
 if(!isMap(data))throw Error('无效汇总');
 if(data.version===1){if(!validColumns(data.columns)||!validRows(data.columns,data.rows))throw Error('无效汇总');if(data.generatedAt)$('content').append(el('p','此报表时间：'+stamp(data.generatedAt),'stamp'));if(!data.rows.length){message('归档中没有记录','该来源已接入，但此归档未返回可展示的明细。');return;}table(data.columns,data.rows,$('content'));return;}
 if(data.version!==2||!validISO(data.generatedAt)||!Array.isArray(data.tables)||!data.tables.length||data.tables.length>40||!data.tables.every(v2Table)||new Set(data.tables.map(t=>t.id)).size!==data.tables.length)throw Error('无效历史汇总');
 $('content').append(el('p','此报表时间：'+stamp(data.generatedAt),'stamp'));const tabs=el('div',null,'tabs history-tabs'),body=el('div');$('content').append(tabs,body);
 const show=t=>{for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.table===t.id));body.replaceChildren();showHistoryTable(t,body);};for(const t of data.tables){const b=btn(t.label,()=>show(t));b.dataset.table=t.id;tabs.append(b);}show(data.tables[0]);
}
function validDay(s){if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return false;const n=Date.parse(s+'T00:00:00Z');return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===s;}
function sourceKey(row){return JSON.stringify([row.day,row.source,row.release,row.asset,row.subject,row.coverage]);}
function sourceDimensions(r){return isMap(r)&&Object.hasOwn(sourceNames,r.source)&&['asset','release','subject','coverage'].every(k=>typeof r[k]==='string');}
const sourceTimeFormatters=new Map();
function formatSourceTime(value,zone){if(!sourceTimeFormatters.has(zone))sourceTimeFormatters.set(zone,new Intl.DateTimeFormat('en-GB',{timeZone:zone,hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}));return sourceTimeFormatters.get(zone).format(new Date(value));}
function sourceDetails(data){
 if(!isMap(data)||data.version!==1||data.zone!=='Asia/Shanghai'||!validISO(data.collectedAt)||!validDay(data.start)||!validDay(data.end)||data.end<data.start||!Array.isArray(data.rows)||data.rows.length>200000||data.rows.some(r=>!sourceDimensions(r)||!validDay(r.day)||r.day<data.start||r.day>data.end||!Number.isSafeInteger(r.requests)||r.requests<0)||data.eventsTruncated!=null&&typeof data.eventsTruncated!=='boolean')throw Error('来源报表格式不符');
 if(data.asOf!=null&&(!validISO(data.asOf)||Date.parse(data.asOf)>Date.parse(data.collectedAt)))throw Error('来源截止时刻无效');const cutoff=Date.parse(data.asOf||data.collectedAt);
 const daily=new Map(),format=asset=>asset.includes('.')?asset.split('.').pop().toUpperCase():'其他';let dailyTotal=0;
 for(const r of data.rows){const key=sourceKey(r);if(daily.has(key)||!Number.isSafeInteger(dailyTotal+=r.requests))throw Error('每日来源记录重复或溢出');daily.set(key,{day:r.day,source:r.source,asset:r.asset,release:r.release,subject:r.subject,coverage:r.coverage,requests:r.requests,format:format(r.asset)});}
 const events=data.events;if(events!=null&&!Array.isArray(events))throw Error('精确时刻报表格式不符');if(data.eventsTruncated&&events==null)throw Error('明细截断标记无对应记录');
 const recorded=new Map(),seen=new Set(),detail=[];
 for(const r of events||[]){
  if(!sourceDimensions(r)||typeof r.occurredAt!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(r.occurredAt)||!validISO(r.occurredAt)||new Date(r.occurredAt).toISOString().replace('.000Z','Z')!==r.occurredAt||Date.parse(r.occurredAt)>cutoff||!Number.isSafeInteger(r.requests)||r.requests<=0)throw Error('精确时刻记录无效');
  const day=localDay(r.occurredAt,'Asia/Shanghai'),key=sourceKey({...r,day}),entry=daily.get(key),identity=JSON.stringify([key,r.occurredAt]);if(!entry||seen.has(identity))throw Error('精确时刻无法匹配每日来源记录');seen.add(identity);
  const count=(recorded.get(key)||0)+r.requests;if(!Number.isSafeInteger(count)||count>entry.requests)throw Error('精确时刻次数超过每日归因次数');recorded.set(key,count);detail.push({...entry,occurredAt:r.occurredAt,requests:r.requests});
 }
 for(const [key,r] of daily){const remainder=r.requests-(recorded.get(key)||0);if(remainder>0)detail.push({...r,occurredAt:null,requests:remainder});}
 return {daily:[...daily.values()],detail,hasEvents:events!=null,truncated:data.eventsTruncated===true};
}
const unknownReasons={estimated:'同一采样区间可比；仅为估算',missing_baseline:'缺少可比较的计数基线',asset_changed:'附件发生替换、上架或下架，不能比较',counter_reset:'GitHub 计数发生回退或重置',attribution_exceeds_raw:'已归因请求超过原始增量，无法估算',legacy_time_unknown:'旧记录只有日期，不能分配到此采样区间',coverage_unknown:'精确归因覆盖不完整或未取得',boundary_time_unknown:'采样边界不能精确对齐'};
function unknownReconciliation(value,data){
 const invalid=()=>({rows:[],status:'invalid',note:''});
 if(value==null)return {rows:[],status:'missing',note:''};
 const utc=v=>validISO(v)&&/(?:Z|\+00:00)$/.test(v),count=v=>v===null||Number.isSafeInteger(v)&&v>=0,raw=v=>v===null||Number.isSafeInteger(v);
 if(!isMap(value)||value.version!==1||value.method!=='release_delta_minus_requests'||!utc(value.asOf)||value.coverageSince!==null&&!utc(value.coverageSince)||value.coverageSince!==null&&Date.parse(value.coverageSince)>Date.parse(value.asOf)||Date.parse(value.asOf)>Date.parse(data.asOf||data.collectedAt)||!isMap(value.assets)||!Array.isArray(value.intervals))return invalid();
 const assets=new Map();for(const [id,a] of Object.entries(value.assets)){if(!/^\d+$/.test(id)||!isMap(a)||['release','asset','subject','coverage'].some(k=>typeof a[k]!=='string'))return invalid();assets.set(id,{release:a.release,asset:a.asset,subject:a.subject,coverage:a.coverage,format:a.asset.includes('.')?a.asset.split('.').pop().toUpperCase():'其他'});}
 const rows=[],windows=value.intervals.slice().sort((a,b)=>Date.parse(a?.start)-Date.parse(b?.start)),cutoff=Date.parse(value.asOf),coverage=value.coverageSince===null?null:Date.parse(value.coverageSince);let prev=null;
 for(const period of windows){
  if(!isMap(period)||!utc(period.start)||!utc(period.end)||Date.parse(period.end)<=Date.parse(period.start)||!Array.isArray(period.rows))return invalid();const start=Date.parse(period.start),end=Date.parse(period.end);
  if(prev!==null&&start<prev)return invalid();prev=end;const ids=new Set();
  for(const r of period.rows){
   if(!isMap(r)||typeof r.assetId!=='string'||!assets.has(r.assetId)||ids.has(r.assetId)||!Object.hasOwn(unknownReasons,r.status)||!Object.hasOwn(r,'rawDelta')||!Object.hasOwn(r,'tracked')||!Object.hasOwn(r,'unknown')||!raw(r.rawDelta)||!count(r.tracked)||!count(r.unknown))return invalid();ids.add(r.assetId);
   const valid=r.status==='estimated';
   if(valid){if(coverage===null||start<coverage||end>cutoff||r.rawDelta===null||r.tracked===null||r.unknown===null||r.rawDelta<r.tracked||r.unknown!==r.rawDelta-r.tracked)return invalid();}
   else if(r.unknown!==null)return invalid();
   rows.push({...assets.get(r.assetId),startAt:period.start,endAt:period.end,rawDelta:r.rawDelta,trackedRequests:r.tracked,unknownEstimate:r.unknown,valid,reason:unknownReasons[r.status]});
  }
 }
 const note='精确归因覆盖起点：'+(value.coverageSince===null?'未取得':stamp(value.coverageSince))+'；对账统计截止：'+stamp(value.asOf)+'。原始计数覆盖与精确归因覆盖不是同一件事。';return {rows,status:'ready',note};
}
function unknownSlice(report,filter,data,lower){
 const scope=report.rows.filter(r=>['subject','coverage','format','release'].every(k=>!filter[k]||filter[k]===r[k]));const selected=scope.filter(r=>filter.days==='all'||localDay(r.startAt,'Asia/Shanghai')>=lower&&localDay(r.endAt,'Asia/Shanghai')<=data.end).sort((a,b)=>Date.parse(b.endAt)-Date.parse(a.endAt)||a.asset.localeCompare(b.asset));
 const comparable=selected.filter(r=>r.valid);let estimate=0,raw=0,tracked=0;for(const r of comparable){estimate+=r.unknownEstimate;raw+=r.rawDelta;tracked+=r.trackedRequests;}
 if(!Number.isSafeInteger(estimate)||!Number.isSafeInteger(raw)||!Number.isSafeInteger(tracked))return {rows:[],comparable:0,estimate:null,raw:null,tracked:null,status:'invalid'};
 return {rows:selected,comparable:comparable.length,estimate:comparable.length?estimate:null,raw:comparable.length?raw:null,tracked:comparable.length?tracked:null,status:report.status};
}
function unknownStatus(view){if(view.status==='invalid')return '对账记录不符合预期，不能估算';if(view.status==='missing')return '尚无可读取的同窗口对账';if(!view.comparable)return '当前范围没有可比采样窗口';return (view.comparable===view.rows.length?'可比窗口 ':'部分可比窗口 ')+num(view.comparable)+' / '+num(view.rows.length);}
function drawUnknown(view,report,host,zoneLabel){
 const note=el('div',null,'sheet unknown-note');note.append(el('h2','Unknown · 采样区间对账'),el('p','Unknown 估算 = 同一可比区间的 GitHub Release 附件原始下载计数增量 − 三入口已归因请求。GitHub 下载计数与请求次数口径、延迟可能不同；不是逐笔下载事实、人数或第四种已识别入口。','muted'));
 note.append(el('p',unknownStatus(view),'history-count'));if(view.comparable){note.append(cardset([['可比区间 GitHub 原始增量',num(view.raw)],['同区间已归因请求',num(view.tracked)],['Unknown 估算',num(view.estimate)]]));if(view.comparable!==view.rows.length)note.append(el('p','上面仅为可比较的部分区间合计，其他窗口没有可靠估算。','coverage-note'));}
 if(report.note)note.append(el('p',report.note,'coverage-note'));host.append(note);
 if(!view.rows.length){host.append(el('p','无法对账不代表 Unknown 为零。启用采集前的记录只有原始计数或日期，不知道下载入口与请求时刻。','notice'));return;}
 host.append(el('p','下表时间是 GitHub 原始计数的采样区间（'+zoneLabel+'），不是请求发生时间。Unknown 的逐笔时刻未知；归因启用前或不可比较的窗口保留原始计数，无法估算则显示 —。','coverage-note'));
 const cols=[{key:'from',label:'采样开始'},{key:'to',label:'采样结束'},{key:'subject',label:'科目'},{key:'coverage',label:'版次'},{key:'asset',label:'附件'},{key:'rawDelta',label:'GitHub 原始增量'},{key:'trackedRequests',label:'已归因请求'},{key:'unknownEstimate',label:'Unknown 估算'},{key:'state',label:'对账状态'},{key:'reason',label:'说明'}];
 table(cols,view.rows.map(r=>({...r,from:stamp(r.startAt),to:stamp(r.endAt),state:r.valid?'估算（请求时刻未知）':'不可估算（请求时刻未知）'})),host,'查找采样日期、附件或说明');
}
function sources(data){
 const report=sourceDetails(data),reconciliation=unknownReconciliation(data.reconciliation,data),rows=report.daily,f=sourceState||(sourceState={days:'7',source:'',subject:'',format:'',coverage:'',release:'',mode:'detail'}),zone=$('zone').value,zoneLabel=zone==='UTC'?'UTC':'北京时间';
 $('content').append(el('p','采集：'+stamp(data.collectedAt)+' · '+(data.asOf?'固定统计截止 '+stamp(data.asOf)+' · ':'')+'归档日期窗口 '+data.start+' 至 '+data.end+'（北京时间；不代表窗口内每一天都已接入）','stamp'));
 $('content').append(el('p','日期范围按归档北京时间筛选；精确请求时间按所选时区（'+zoneLabel+'）显示。仅有每日计数的旧记录仍保留北京时间日期，不能换算出请求时分秒。','coverage-note'));
 if(report.truncated)$('content').append(el('p','此归档标明精确明细未完整保留；更早或缺失的时刻按每日归因剩余次数显示，不猜测请求时间。','coverage-note'));
 else if(!report.hasEvents)$('content').append(el('p','此归档只保存每日计数，未取得精确请求时刻。','coverage-note'));
 const bar=el('div',null,'controls'),out=el('div');$('content').append(bar,out);
 bar.append(selectBox('归档日期（北京时间）',[['1','最后 1 天'],['7','最后 7 天'],['30','最后 30 天'],['all','全部归档']],f.days,v=>{f.days=v;draw();}));
 const sourceFilter=selectBox('入口',[['','全部'],...Object.entries(sourceNames)],f.source,v=>{f.source=v;if(v&&f.mode==='unknown')f.mode='detail';draw();});bar.append(sourceFilter);
 function openUnknown(){f.source='';sourceFilter.querySelector('select').value='';f.mode='unknown';draw();}
 for(const [key,title] of [['subject','科目'],['coverage','版次'],['format','格式'],['release','发行页']]){
  const vals=[...new Set(rows.map(x=>x[key]).filter(Boolean))].sort();if(f[key]&&!vals.includes(f[key]))f[key]='';bar.append(selectBox(title,[['','全部'],...vals.map(v=>[v,v])],f[key],v=>{f[key]=v;draw();}));
 }
 const dims=['source','subject','coverage','format','release'];
 function draw(){
  const lower=f.days==='all'?data.start:dateBefore(data.end,Number(f.days)-1),matches=r=>r.day>=lower&&dims.every(k=>!f[k]||f[k]===r[k]);
  const show=rows.filter(matches).sort((a,b)=>b.day.localeCompare(a.day)||b.requests-a.requests||a.asset.localeCompare(b.asset));
  const compare=unknownSlice(reconciliation,f,data,lower),estimate=f.source?null:compare.estimate;
  const details=report.detail.filter(matches).sort((a,b)=>b.day.localeCompare(a.day)||(b.occurredAt||'').localeCompare(a.occurredAt||'')||a.asset.localeCompare(b.asset));
  const counts=Object.fromEntries(Object.keys(sourceNames).map(k=>[k,0]));for(const r of show)counts[r.source]+=r.requests;const total=Object.values(counts).reduce((a,b)=>a+b,0),known=details.reduce((n,r)=>n+(r.occurredAt?r.requests:0),0);
  out.replaceChildren(el('h2','已归因 '+num(total)+' 次'));const split=el('div',null,'split');out.append(split);
  for(const [k,n] of Object.entries(sourceNames)){const box=el('div'),count=counts[k],meter=el('progress');meter.max=100;meter.value=total?100*count/total:0;meter.setAttribute('aria-label',n+'占比');box.append(el('span',n),el('b',num(count)),meter,el('small',total?(count/total*100).toFixed(1)+'%':'无占比'));split.append(box);}
  const unknownCard=el('div',null,'unknown-card');unknownCard.append(el('span','Unknown'),el('b',estimate===null?'—':num(estimate)),el('small',f.source?'整体对账，请选择全部入口':unknownStatus(compare)),btn('查看对账',openUnknown,'unknown-detail'));split.append(unknownCard);
  out.append(el('p','三入口占比只按已归因请求计算，Unknown 为独立估算，不计入这些占比或请求总计。','coverage-note'));
  out.append(el('p','有明确时分秒 '+num(known)+' 次 · 时刻未知 '+num(total-known)+' 次。明细已包含在每日总计中，不重复累计。','history-count'));
  const tabs=el('div',null,'tabs attribution-tabs');for(const [mode,label] of [['detail','时间明细'],['daily','每日汇总'],['unknown','Unknown 对账']]){const b=btn(label,()=>{if(mode==='unknown'){openUnknown();return;}f.mode=mode;draw();});b.dataset.view=mode;b.setAttribute('aria-pressed',String(f.mode===mode));tabs.append(b);}out.append(tabs);
  if(f.mode==='unknown'){drawUnknown(compare,reconciliation,out,zoneLabel);return;}
  if(!show.length||!total){out.append(el('p','此归档范围和筛选条件没有已归因请求记录，不表示没有人下载。启用前、未经过统计及未知来源下载无法追溯。','muted'));return;}
  const common=[{key:'label',label:'入口'},{key:'subject',label:'科目'},{key:'coverage',label:'版次'},{key:'asset',label:'附件'},{key:'requests',label:'请求数'}];
  if(f.mode==='daily'){table([{key:'day',label:'归档日期（北京时间）'},...common],show.map(r=>({...r,label:sourceNames[r.source]})),out,'查找日期或文件');return;}
  out.append(el('p','同一秒内同入口、同附件的请求合并为一行，次数列记录请求数量。时刻未知的行仅按日归档。','muted'));
  table([{key:'displayDate',label:'请求日期'},{key:'displayTime',label:'请求时间（时:分:秒）'},...common],details.map(r=>({...r,label:sourceNames[r.source],displayDate:r.occurredAt?localDay(r.occurredAt,zone)+'（'+zoneLabel+'）':r.day+'（北京时间）',displayTime:r.occurredAt?formatSourceTime(r.occurredAt,zone):'时刻未知'})),out,'查找日期、时刻或文件');
 }draw();
}
async function change(){
 const rev=++revision;panel=route();$('owner-activity').setAttribute('aria-pressed',String(panel[0]==='activity'));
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
$('owner-activity').addEventListener('click',()=>{if(manifest)location.hash='activity';});
$('owner-logout').addEventListener('click',async()=>{clearPrivate();try{const r=await fetch('/auth/logout',{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'same-origin'});if(!r.ok)throw Error('logout');location.replace('/');}catch{message('退出未确认','请重新加载后再退出；当前报表已经清除。');}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkExpiry();});
window.addEventListener('hashchange',()=>{if(manifest)change();});window.addEventListener('pagehide',()=>{cancelled=true;clearPrivate();});window.addEventListener('pageshow',e=>{if(e.persisted&&cancelled)begin();});
begin();
})();