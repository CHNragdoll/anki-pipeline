(() => {
  if (typeof D !== 'object' || typeof element !== 'function') return;
  const style = element('style', {}, `
    .atlas-live-controls { display:flex; flex-wrap:wrap; align-items:center; gap:12px; }
    .atlas-live-controls label { margin-left:auto; }
    .atlas-live-output { margin-top:12px; }
    .atlas-live-bars { display:grid; grid-template-columns: minmax(90px, 2fr) 4fr auto; gap:6px 10px; align-items:center; }
    .atlas-live-track { height:9px; border-radius:4px; background:var(--soft); overflow:hidden; }
    .atlas-live-track span { display:block; height:100%; background:var(--blue); }
    .atlas-live-heat { display:grid; grid-template-columns:repeat(7,minmax(30px,1fr)); gap:4px; }
    .atlas-live-heat span { text-align:center; border:1px solid var(--line); border-radius:4px; padding:5px 1px; font-size:12px; }
  `);
  document.head.append(style);

  const atlas = window.StarRosterForecast;
  if (!atlas) return;
  const archive = D.history.downloads || {};
  const data = atlas.downloadTimeline(archive.samples || {}, archive.assets || {});
  const day = atlas.beijingDay;
  const last = new Map(data.map(sample => [day(sample.time), sample.count]));
  const lastCompleteDate = atlas.previousDay(day(Date.parse(D.collected_at)));
  const daily = Array.from({length: 30}, (_, index) => {
    const date = day(Date.parse(lastCompleteDate) - (29 - index) * 86400000);
    const previous = atlas.previousDay(date);
    return [date, last.has(date) && last.has(previous) ? last.get(date) - last.get(previous) : null];
  });
  const hourly = Array(24).fill(0);
  const covered = Array(24).fill(false);
  const hour = 3600000;
  for (let i = 1; i < data.length; i++) {
    const before = data[i - 1], after = data[i];
    const interval = after.time - before.time;
    if (interval <= 0 || interval > 8 * hour || after.time < Date.parse(D.collected_at) - 30 * 24 * hour) continue;
    for (let start = before.time; start < after.time;) {
      const end = Math.min(after.time, (Math.floor(start / hour) + 1) * hour);
      const clock = (new Date(start).getUTCHours() + 8) % 24;
      covered[clock] = true;
      hourly[clock] += (after.count - before.count) * (end - start) / interval;
      start = end;
    }
  }

  function bars(rows) {
    const host = element('div', {class: 'atlas-live-bars'});
    const max = Math.max(1, ...rows.map(([, value]) => value || 0));
    for (const [label, value, detail] of rows) {
      const bar = element('div', {class: 'atlas-live-track', 'aria-hidden': 'true'});
      bar.append(element('span', {style: `width:${(value || 0) * 100 / max}%`}));
      host.append(element('span', {}, label), bar, element('span', {}, detail ?? num(value)));
    }
    return host;
  }

  function heat() {
    const host = element('div', {class: 'atlas-live-heat'});
    for (const dayName of ['一', '二', '三', '四', '五', '六', '日']) host.append(element('span', {}, dayName));
    const offset = ((new Date(daily[0]?.[0]).getUTCDay() + 6) % 7) || 0;
    for (let index = 0; index < offset; index++) host.append(element('i'));
    const max = Math.max(1, ...daily.map(([, value]) => value || 0));
    for (const [date, value] of daily) {
      const title = `${date} · ${value === null ? '缺少相邻采样' : num(value) + ' 次'}`;
      host.append(element('span', {
        title, 'aria-label': title,
        style: value === null ? '' : `background:color-mix(in srgb,var(--blue) ${8 + 38 * value / max}%,var(--paper))`
      }, date.slice(5).replace('-', '/') + ' ' + num(value)));
    }
    return host;
  }

  function waterfall() {
    const rows = daily.slice(-14).filter(([, value]) => value !== null);
    const total = rows.reduce((sum, [, value]) => sum + value, 0);
    const width = 720, height = 225;
    const svg = svgEl('svg', {viewBox: `0 0 ${width} ${height}`, role:'img', 'aria-label': '最近 14 天下载增量瀑布图'});
    const scale = value => 182 - value / Math.max(1, total) * 150;
    const step = 660 / Math.max(1, rows.length + 1);
    let sum = 0;
    for (const [i, [date, value]] of [...rows, ['合计', total]].entries()) {
      const start = date === '合计' ? 0 : sum;
      const x = 30 + i * step, y = scale(start + value);
      const bar = svgEl('rect', {x, y, width: step * .72, height: Math.max(1, scale(start) - y),
        fill: date === '合计' ? 'var(--blue)' : 'var(--teal)'});
      bar.append(svgEl('title', {}, date + ' · ' + num(value) + ' 次'));
      svg.append(bar, svgEl('text', {x: x + step * .36, y: 202, 'text-anchor': 'middle'}, date.length > 2 ? date.slice(5) : date));
      sum += value;
    }
    return svg;
  }

  function concentration() {
    const rows = (D.download_slots || []).map(slot => [slot.label, slot.points?.at(-1)?.total])
      .filter(([, value]) => Number.isFinite(value)).sort((a,b) => b[1] - a[1]);
    const total = rows.reduce((sum, [, value]) => sum + value, 0);
    let cumulative = 0;
    return bars(rows.slice(0, 12).map(([name,value]) => {
      cumulative += value;
      return [name, value, `${num(value)} · 累计 ${num(Math.round(1000 * cumulative / Math.max(1, total)) / 10)}%`];
    }));
  }

  const host = document.querySelector('#download-history');
  if (!host) return;
  const details = element('details');
  const select = element('select', {'aria-label':'实时下载图'});
  const choices = [
    ['下载日历热力图', heat, '最近 30 天 · 北京时间 · 数字是当日观察到的增量。'],
    ['下载增长瀑布图', waterfall, '最近 14 天 · 仅累加有相邻采样的日期。'],
    ['下载时段分布', () => bars(hourly.map((value, hour) => [String(hour).padStart(2, '0') + ':00', covered[hour] ? Math.round(value) : null])),
      '近 30 天 · 北京时间 · 按采样区间与各小时的重叠比例分配，只作估算。'],
    ['下载栏目集中度', concentration, '按各栏目最新跨版本累计排名，显示前 12 项及其累计占比。']
  ];
  for (const [index, [name]] of choices.entries()) select.append(element('option', {value: String(index)}, name));
  const label = element('label', {}, '图表 ');
  label.append(select);
  const output = element('div', {class: 'atlas-live-output'});
  const controls = element('div', {class:'atlas-live-controls'});
  controls.append(label);
  details.append(element('summary', {}, '查看实时下载图谱'), controls, output);
  host.prepend(details);
  function render() {
    const [, draw, note] = choices[Number(select.value)];
    output.replaceChildren(element('p', {class:'hint'}, note));
    if (data.length < 2) output.append(element('p', {class:'muted'}, '暂无足够的下载采样。'));
    else output.append(draw());
  }
  details.addEventListener('toggle', () => { if (details.open) render(); });
  select.addEventListener('change', render);
})();

(() => {
  const main = document.querySelector('main');
  const clock = window.StarRosterForecast;
  if (!main || !clock || typeof D !== 'object') return;
  const hour = 3600000, dayLength = 24 * hour;
  const today = clock.beijingDay(Date.parse(D.collected_at));
  const closed = clock.previousDay(today);
  const lastTraffic = Object.keys(D.history.views || {}).filter(date=>date<D.collected_at.slice(0,10)).sort().at(-1);
  const colors = ['#286c95','#148780','#d49b3e','#c95d58','#7468a6','#5d9366','#648aa4','#92765f','#3c546a'];
  const color = index => colors[index % colors.length];
  const total = values => values.reduce((sum, value) => sum + value, 0);
  const mean = values => values.length ? total(values) / values.length : 0;
  const ordered = rows => rows.slice().sort((a,b) => b[1] - a[1]);
  const group = (rows, key) => {
    const result = new Map();
    for (const row of rows) {
      const id = key(row);
      if (!result.has(id)) result.set(id, []);
      result.get(id).push(row);
    }
    return result;
  };

  const svgText = (value, x, y, attrs = {}) => svgEl('text', {x,y,...attrs}, value);
  function svg(label, width, height) {
    return svgEl('svg', {viewBox:`0 0 ${width} ${height}`, class:'atlas-print-chart', role:'img', ...(label?{'aria-label':label}:{})});
  }
  function mark(host, tag, attrs, label) {
    const node = svgEl(tag, attrs);
    if (label) node.append(svgEl('title', {}, label));
    host.append(node);
    return node;
  }
  const missing = () => element('p', {class:'muted'}, '这个日期范围内暂无足够可比数据。');
  const number = x => Number.isFinite(x) ? num(Math.round(x*10)/10) : '—';
  const dayLabel = date => date.slice(5);

  const panel = element('section', {id:'desktop-operations-atlas'});
  const period = element('select', {'aria-label':'图谱日期范围'});
  for (const [value,label] of [[14,'近 14 天'],[30,'近 30 天'],[90,'近 90 天']])
    period.append(element('option', {value}, label));
  let savedPeriod;
  try { savedPeriod=sessionStorage.getItem('star-roster-atlas-period'); } catch {}
  period.value = ['14','30','90'].includes(savedPeriod) ? savedPeriod : '30';
  const rangeLabel = element('label', {}, '范围 ');
  rangeLabel.append(period);
  const toolbar = element('div', {class:'atlas-toolbar'});
  const navigation = element('nav', {class:'atlas-topics','aria-label':'跳到图表主题'});
  const controls = element('div', {class:'atlas-picker'});
  controls.append(element('h2', {}, '运营图谱'),rangeLabel);
  toolbar.append(controls,navigation);
  const output = element('div', {id:'atlas-live-figure'});
  const dialog = element('dialog', {class:'atlas-detail','aria-labelledby':'atlas-detail-title'});
  const detailTitle = element('h3', {id:'atlas-detail-title'});
  const close = element('button', {type:'button'}, '关闭');
  const detailHead = element('div', {class:'atlas-detail-head'});
  const detailBody = element('div', {class:'atlas-detail-body'});
  detailHead.append(detailTitle,close);
  dialog.append(detailHead,detailBody);
  close.addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',()=>detailBody.replaceChildren());
  panel.append(toolbar,output,dialog);
  main.prepend(panel);
  document.head.append(element('style', {}, `
    .atlas-toolbar { position:sticky; top:0; z-index:4; background:var(--paper); padding:8px 0 10px; border-bottom:1px solid var(--line); }
    .atlas-picker { display:flex; align-items:center; justify-content:space-between; gap:8px 16px; }
    .atlas-picker h2 { margin:0; }
    .atlas-topics { display:flex; gap:6px; overflow:auto; padding:8px 2px 2px; }
    .atlas-topics button { white-space:nowrap; padding:3px 8px; font-size:13px; }
    .atlas-collection { margin:16px 0 24px; }
    .atlas-collection h3 { margin:0 0 10px; font-size:17px; }
    .atlas-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr)); gap:10px; }
    .atlas-card { min-width:0; padding:10px; border:1px solid var(--line); border-radius:12px; }
    .atlas-card-head { display:flex; justify-content:space-between; align-items:flex-start; gap:6px; min-height:32px; }
    .atlas-card h4 { margin:0; font-size:14px; line-height:1.4; }
    .atlas-card button { flex:none; padding:1px 7px; font-size:12px; }
    .atlas-print-chart { display:block; width:100%; background:#fff; --line:#dbe6ed; --paper:#fff; --ink:#163348; --muted:#577181; }
    .atlas-print-chart text { fill:var(--ink); font:12px -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif; }
    .atlas-print-chart .atlas-axis-unit { font-weight:600; }
    .atlas-preview { height:156px; overflow:hidden; margin-top:4px; }
    .atlas-preview svg { max-height:132px; overflow:hidden; }
    .atlas-preview details { display:none; }
    .atlas-preview > div > p.hint { margin:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .atlas-preview table { font-size:12px; }
    .atlas-detail { color:var(--ink); background:var(--paper); border:1px solid var(--line); border-radius:14px; max-height:85vh; width:min(850px,calc(100% - 36px)); max-width:100%; padding:0; overflow:auto; }
    .atlas-detail::backdrop { background:#14213280; }
    .atlas-detail-head { position:sticky; top:0; z-index:1; display:flex; justify-content:space-between; align-items:center; gap:12px; background:var(--paper); padding:12px 16px; border-bottom:1px solid var(--line); }
    .atlas-detail-head h3 { margin:0; }
    .atlas-detail-body { padding:8px 16px 16px; }
    .atlas-detail-body svg { max-height:62vh; }
    #desktop-operations-atlas th,#desktop-operations-atlas td { padding:4px 7px; }
    #desktop-operations-atlas td.num { text-align:right; }
    #desktop-operations-atlas .atlas-list { display:grid; grid-template-columns:minmax(7ch,2fr) minmax(5ch,3fr) auto; align-items:center; gap:3px 6px; font-size:13px; }
    #desktop-operations-atlas .atlas-list > span { overflow-wrap:anywhere; }
  `));

  function table(headers, rows, collapse = true) {
    const wrap = element('div', {class:'table-scroll'});
    const body = element('tbody'), head = element('tr'), table = element('table');
    for (const name of headers) head.append(element('th',{scope:'col'},name));
    const thead = element('thead');
    thead.append(head); table.append(thead,body); wrap.append(table);
    for (const row of rows) {
      const tr = element('tr');
      row.forEach((value,i) => tr.append(element(i ? 'td' : 'th', i ? {class:'num'} : {scope:'row'},
        typeof value === 'number' ? number(value) : String(value ?? '—'))));
      body.append(tr);
    }
    if (!collapse) return wrap;
    const details = element('details');
    details.append(element('summary', {}, '查看数值'),wrap);
    return details;
  }

  function legend(graph, labels, x, y, paints = labels.map((_,i)=>color(i))) {
    labels.forEach((label,i)=>{
      mark(graph,'rect',{x,y:y-9,width:11,height:9,fill:paints[i]});
      graph.append(svgText(label,x+15,y));
      x+=Math.max(45,25+Array.from(label).reduce((n,c)=>n+(c.charCodeAt(0)>255?12:7),0));
    });
  }

  function ticks(low, high, count=4, integers=true) {
    const raw=(high-low)/count || 1;
    const base=10**Math.floor(Math.log10(raw));
    const step=Math.max(integers?1:0,([1,2,2.5,5,10].find(n=>n*base>=raw))*base);
    const start=Math.floor(low/step)*step, stop=Math.ceil(high/step)*step;
    return Array.from({length:Math.round((stop-start)/step)+1},(_,i)=>start+i*step);
  }

  function heatPaint(value, max) {
    if(!Number.isFinite(value)) return '#eef2f5';
    const ratio=Math.max(0,Math.min(1,value/max));
    return `rgb(${Math.round(233-202*ratio)},${Math.round(244-134*ratio)},${Math.round(249-92*ratio)})`;
  }

  function bars(rows, headers=['类别','数量'], stacked=false) {
    if(!rows.some(row=>row.slice(1).some(Number.isFinite))) return missing();
    const l=Math.min(330,Math.max(92,...rows.map(([name])=>Array.from(name).reduce((n,c)=>n+(c.charCodeAt(0)>255?12:7),12))));
    const r=703, top=34, step=Math.max(27,(headers.length-1)*12+10);
    const bottom=top+step*rows.length;
    const totals=rows.map(([, ...values])=>stacked ? total(values.filter(Number.isFinite)) : Math.max(0,...values.filter(Number.isFinite)));
    const scale=ticks(Math.min(0,...rows.flatMap(row=>row.slice(1)).filter(Number.isFinite)),Math.max(1,...totals));
    const x=v=>l+(r-l)*(v-scale[0])/(scale.at(-1)-scale[0]);
    const graph=svg('',750,bottom+35);
    if(headers.length>2)legend(graph,headers.slice(1),l,17);
    scale.forEach(v=>{
      mark(graph,'line',{x1:x(v),x2:x(v),y1:top,y2:bottom,stroke:'var(--line)'});
      graph.append(svgText(number(v),x(v),bottom+20,{'text-anchor':'middle'}));
    });
    rows.forEach(([name,...values],i)=>{
      const y=top+step*i;
      graph.append(svgText(name.length>39?name.slice(0,37)+'…':name,l-8,y+step/2+4,{'text-anchor':'end'}));
      let offset=0;
      values.forEach((v,j)=>{
        if(!Number.isFinite(v))return;
        const a=x(stacked?offset:0), b=x((stacked?offset:0)+v);
        const h=headers.length>2&&!stacked?8:15, barY=y+(stacked?6:4+j*11);
        mark(graph,'rect',{x:Math.min(a,b),y:barY,width:Math.abs(b-a),height:h,fill:color(j)},name+' · '+headers[j+1]+' · '+number(v));
        if(!stacked)graph.append(svgText(number(v),Math.max(a,b)+5,barY+h));
        offset+=v;
      });
    });
    const result=element('div');
    result.append(graph,table(headers,rows));
    return result;
  }

  function matrix(names, rows, label, hourly=false) {
    if(!rows.length || !names.length || !rows.some(r=>r.slice(1).some(Number.isFinite)))return missing();
    const max=Math.max(1,...rows.flatMap(r=>r.slice(1)).filter(Number.isFinite));
    const left=94, cell=570/names.length, height=Math.min(29,440/rows.length), top=18, bottom=top+height*rows.length;
    const graph=svg(label,760,bottom+66);
    const palette=['#ffffd9','#edf8b1','#c7e9b4','#7fcdbb','#41b6c4','#1d91c0','#225ea8','#0c2c84'];
    const paint=value=>{
      if(!Number.isFinite(value))return '#fff';
      if(!hourly)return heatPaint(value,max);
      return palette[Math.min(palette.length-1,Math.floor(Math.max(0,value)/max*palette.length))];
    };
    names.forEach((name,i)=>{
      if(hourly&&i%2)return;
      const x=left+cell*(i+.5), y=bottom+17;
      const attrs=hourly?{'text-anchor':'middle'}:{'text-anchor':'end',transform:`rotate(-30 ${x} ${y})`};
      graph.append(svgText(name,x,y,attrs));
    });
    rows.forEach(([name,...values],i)=>{
      const y=top+i*height;
      if(height>=14||i%Math.ceil(14/height)===0)
        graph.append(svgText(name,left-8,y+height*.7,{'text-anchor':'end'}));
      values.forEach((value,j)=>{
        const x=left+j*cell;
        mark(graph,'rect',{x,y,width:cell,height,fill:paint(value),stroke:hourly?'none':'#fff'},name+' · '+names[j]+' · '+number(value));
        if(!hourly&&cell>44&&height>=14&&Number.isFinite(value))
          graph.append(svgText(number(value),x+cell/2,y+height*.7,{'text-anchor':'middle',style:value/max>.58?'fill:white':''}));
      });
    });
    const scaleHeight=Math.min(200,bottom-top), scaleY=top+(bottom-top-scaleHeight)/2;
    for(let i=0;i<32;i++)mark(graph,'rect',{x:677,y:scaleY+(31-i)/32*scaleHeight,width:12,height:scaleHeight/32+.4,fill:paint(max*i/31)});
    for(const f of [0,.25,.5,.75,1])graph.append(svgText(number(max*f),694,scaleY+scaleHeight*(1-f)+4));
    if(hourly)graph.append(svgText('北京时间小时',left+285,bottom+39,{'text-anchor':'middle'}));
    const box=element('div');
    box.append(graph,table(['类别',...names],rows));
    return box;
  }

  function axes(rows, labels, mode='line', unit='', paints=labels.map((_,i)=>color(i)), intraday=false) {
    const valid = rows.filter(row => row.slice(1).some(Number.isFinite));
    if (!valid.length) return missing();
    const width=750, height=310, left=62, right=mode==='rank'?641:719, top=55, bottom=242;
    const all=valid.flatMap(r=>r.slice(1)).filter(Number.isFinite);
    const isRank=mode==='rank', stacked=mode==='area'||mode==='stack';
    const sumSign=(row,sign)=>total(row.slice(1).filter(n=>Number.isFinite(n)&&sign*n>0));
    const max = Math.max(1,...(stacked ? valid.map(row=>sumSign(row,1)) : all));
    const min = isRank ? 1 : Math.min(0,...(stacked ? valid.map(row=>sumSign(row,-1)):all));
    const scale=isRank?Array.from({length:max},(_,i)=>i+1):ticks(min,max,4,unit!=='占比（%）');
    const low=scale[0],high=scale.at(-1);
    const padded=mode==='bar'||mode==='stack'||rows.length===1;
    const atHour = value => left + (right-left)*value/24;
    const sampleHours = intraday ? rows.map(([time])=>{
      const [h,m,s]=time.split(':').map(Number);
      return h+m/60+s/3600;
    }) : [];
    const x = index => intraday ? atHour(sampleHours[index]) :
      left + (right-left)*(index+(padded ? .5 : 0))/(rows.length-(padded?0:1));
    const y = value => isRank ? top+(value-low)/(Math.max(1,high-low))*(bottom-top) :
      bottom-(value-low)/Math.max(1,high-low)*(bottom-top);
    const graph = svg('',width,height);
    if(labels.length>1&&!isRank)legend(graph,labels,left,19,paints);
    if(unit)graph.append(svgText(unit,left,43,{class:'atlas-axis-unit'}));
    for(const v of scale) {
      mark(graph,'line',{x1:left,x2:right,y1:y(v),y2:y(v),stroke:'var(--line)'});
      graph.append(svgText(number(v),left-6,y(v)+4,{'text-anchor':'end'}));
    }
    if(intraday) {
      for(let h=0;h<=24;h+=3) {
        const px=atHour(h);
        mark(graph,'line',{x1:px,x2:px,y1:top,y2:bottom,stroke:'var(--line)'});
        graph.append(svgText(String(h).padStart(2,'0')+':00',px,bottom+19,{'text-anchor':'middle'}));
      }
      graph.append(svgText('采集时间（北京时间）',(left+right)/2,bottom+42,{'text-anchor':'middle'}));
    } else {
      for(let i=0;i<rows.length;i++) if(i===0 || i===rows.length-1 || i%Math.ceil(rows.length/9)===0) {
        const label=rows[i][0];
        const anchor=label.length===10 ? {transform:`rotate(-32 ${x(i)} ${bottom+16})`,'text-anchor':'end'} : {'text-anchor':'middle'};
        graph.append(svgText(label.length===10?dayLabel(label):label,x(i),bottom+16,anchor));
      }
    }
    const positive=rows.map(()=>0), negative=rows.map(()=>0);
    for(const [j,label] of labels.entries()){
      const prior=rows.map((r,i)=>r[j+1]<0?negative[i]:positive[i]);
      const next=rows.map((r,i)=>Number.isFinite(r[j+1]) ? prior[i]+r[j+1] : null);
      let run=[];
      function finish(){
        if(run.length>1){
          const points=run.map(i=>[x(i),y(stacked?next[i]:rows[i][j+1])]);
          if(mode==='area') {
            const lower=run.slice().reverse().map(i=>[x(i),y(prior[i])]);
            mark(graph,'polygon',{points:[...points,...lower].join(' '),fill:paints[j],'fill-opacity':.73});
          } else if(mode==='line'||isRank){
            mark(graph,'polyline',{points:points.join(' '),fill:'none',stroke:paints[j],'stroke-width':1.8,...(mode==='line'&&labels[j]==='UV'?{'stroke-dasharray':'5 3'}:{})});
          }
        }
        run=[];
      }
      rows.forEach((row,i)=>{
        const value=row[j+1];
        if(!Number.isFinite(value)){finish();return;}
        run.push(i);
        const end=y(stacked?next[i]:value), start=y(stacked?prior[i]:0);
        if(mode==='stem') mark(graph,'line',{x1:x(i),x2:x(i),y1:start,y2:end,stroke:value>=0?color(1):color(3),'stroke-width':1.4});
        if(mode==='stack'||mode==='bar') mark(graph,'rect',{x:x(i)-(right-left)/rows.length*.33,y:Math.min(start,end),
          width:(right-left)/rows.length*.66,height:Math.max(1,Math.abs(start-end)),fill:paints[j]},row[0]+' '+label+' '+number(value));
        if(mode==='bar'&&rows.length<=10&&j===0)graph.append(svgText(number(value)+(unit.endsWith('（%）')?'%':''),x(i),Math.min(start,end)-6,{'text-anchor':'middle'}));
        if(mode!=='area'&&mode!=='bar'&&mode!=='stack') mark(graph,'circle',{cx:x(i),cy:end,r:mode==='stem'?3:2.6,fill:mode==='stem'?(value>=0?color(1):color(3)):color(j)},
          row[0]+' '+label+' '+number(value));
      });
      finish();
      if(stacked) next.forEach((v,i)=>{if(v!==null)(rows[i][j+1]<0?negative:positive)[i]=v;});
      if(isRank) {
        const last=rows.at(-1)[j+1];
        if(Number.isFinite(last))graph.append(svgText(label,x(rows.length-1)+10,y(last)+4,{style:`fill:${paints[j]}`}));
      }
    }
    if(mode==='area'||mode==='stack'||(mode==='bar'&&rows.length>10)) {
      const i=rows.findLastIndex(r=>r.slice(1).some(Number.isFinite));
      const value=total(rows[i].slice(1).filter(Number.isFinite));
      graph.append(svgText(number(value),x(i),Math.max(top-3,y(value)-8),{'text-anchor':'end'}));
    }
    const result=element('div');
    if(intraday) {
      const readout=element('p',{class:'readout',id:'intraday-download-readout','aria-live':'polite'},'选择采集点查看累计下载量');
      const withTotals=rows.map(([time,pdf,anki],i)=>{
        const count=pdf+anki;
        const point=mark(graph,'circle',{cx:x(i),cy:y(count),r:4,fill:paints[1],class:'point'});
        interactive(point,`${time}（北京时间）\nPDF：${num(pdf)} 次\nAnki：${num(anki)} 次\n合计：${num(count)} 次`,readout.id);
        return [time,pdf,anki,count];
      });
      result.append(graph,readout,table(['采集时间',...labels,'合计'],withTotals));
      return result;
    }
    result.append(graph,table(['日期',...labels],rows));
    return result;
  }

  function scatter(rows, xLabel, yLabel, bubble=false, logX=false) {
    rows=rows.filter(([,x,y])=>Number.isFinite(x)&&Number.isFinite(y)&&(!logX||x>0));
    if(!rows.length)return missing();
    const l=68,r=710,t=42,b=263;
    const xs=rows.map(a=>a[1]), ys=rows.map(a=>a[2]);
    const minPower=logX?Math.floor(Math.log10(Math.min(...xs))):0;
    const maxPower=logX?Math.ceil(Math.log10(Math.max(...xs))):0;
    const powers=Array.from({length:maxPower-minPower+1},(_,i)=>10**(minPower+i));
    const xTicks=logX?(powers.length>1?powers:[powers[0]/10,powers[0],powers[0]*10]):ticks(0,Math.max(1,...xs),5);
    const yTicks=ticks(Math.min(0,...ys),Math.max(1,...ys),5);
    const coord=logX?Math.log10:v=>v;
    const x=v=>l+(r-l)*(coord(v)-coord(xTicks[0]))/(coord(xTicks.at(-1))-coord(xTicks[0]));
    const y=v=>b-(b-t)*(v-yTicks[0])/(yTicks.at(-1)-yTicks[0]);
    const maxSize=Math.max(1,...rows.map(a=>a[3]||0));
    const graph=svg('',750,318);
    yTicks.forEach(v=>{
      mark(graph,'line',{x1:l,x2:r,y1:y(v),y2:y(v),stroke:v===0?'#a6bcc9':'var(--line)'});
      graph.append(svgText(number(v),l-7,y(v)+4,{'text-anchor':'end'}));
    });
    xTicks.forEach(v=>{
      mark(graph,'line',{x1:x(v),x2:x(v),y1:t,y2:b,stroke:'var(--line)'});
      graph.append(svgText(number(v),x(v),b+18,{'text-anchor':'middle'}));
    });
    graph.append(svgText(xLabel,(l+r)/2,b+42,{'text-anchor':'middle'}),svgText(yLabel,l,26,{class:'atlas-axis-unit'}));
    const peak=Math.max(...ys);
    for(const [i,[label,vx,vy,size]] of rows.entries()){
      const fill=bubble?color(i):`hsl(206 61% ${88-58*i/Math.max(1,rows.length-1)}%)`;
      const radius=bubble&&size>0?Math.max(3,19*Math.sqrt(size/maxSize)):3.7;
      mark(graph,'circle',{cx:x(vx),cy:y(vy),r:radius,fill,'fill-opacity':.72,stroke:fill,'stroke-width':.7},
        [label,number(vx),number(vy),bubble?number(size):''].filter(Boolean).join(' · '));
      if(bubble||vy===peak||ys.filter(value=>value>vy).length<3){
        const right=x(vx)>570;
        graph.append(svgText(/^\d{4}-\d{2}-\d{2}$/.test(label)?dayLabel(label):label.split(' · ')[0],x(vx)+(right?-1:1)*(radius+4),y(vy)-5,{'text-anchor':right?'end':'start'}));
      }
    }
    const result=element('div');
    result.append(graph,table(['记录',xLabel,yLabel,...(bubble?[logX?'卡片数':'近七天增长率（%）']:[])],rows));
    return result;
  }

  function pareto(rows) {
    rows=ordered(rows).filter(r=>r[1]>0);
    if(!rows.length)return missing();
    const full=total(rows.map(r=>r[1])),graph=svg('',750,310);
    const l=65,r=681,t=43,b=260,step=(r-l)/rows.length;
    const scale=ticks(0,rows[0][1]);
    const y=v=>b-(b-t)*v/scale.at(-1);
    const shareY=v=>b-(b-t)*v;
    graph.append(svgText('累计下载（次）',l,26),svgText('累计份额',r,26,{'text-anchor':'end'}));
    scale.forEach(v=>{
      mark(graph,'line',{x1:l,x2:r,y1:y(v),y2:y(v),stroke:'var(--line)'});
      graph.append(svgText(number(v),l-7,y(v)+4,{'text-anchor':'end'}));
    });
    [0,.25,.5,.75,1].forEach(v=>graph.append(svgText(number(v*100)+'%',r+7,shareY(v)+4)));
    let cumulative=0, cutoff;
    const points=rows.map(([name,value],i)=>{
      const x=l+step*i;
      cumulative+=value;
      if(cutoff===undefined&&cumulative/full>=.8)cutoff=i+1;
      mark(graph,'rect',{x,y:y(value),width:step*.83,height:b-y(value),fill:color(0)},name+' · '+number(value));
      return [x+step*.415,shareY(cumulative/full)];
    });
    mark(graph,'polyline',{points:points.join(' '),stroke:color(1),'stroke-width':1.8,fill:'none'});
    mark(graph,'line',{x1:l,x2:r,y1:shareY(.8),y2:shareY(.8),stroke:color(3),'stroke-dasharray':'4 3'});
    mark(graph,'line',{x1:l+step*(cutoff-.5),x2:l+step*(cutoff-.5),y1:shareY(.8),y2:b,stroke:color(3),'stroke-dasharray':'4 3'});
    graph.append(svgText('前 '+cutoff+' 项达到 80%',Math.min(550,l+step*cutoff+5),shareY(.8)-7),svgText('按下载量从高到低（'+rows.length+' 个栏目）',(l+r)/2,288,{'text-anchor':'middle'}));
    const box=element('div');
    box.append(graph,table(['栏目','累计下载'],rows));
    return box;
  }

  function treemap(rows) {
    rows=ordered(rows).filter(([,v])=>v>0).slice(0,14);
    if(!rows.length)return missing();
    const graph=svg('',730,340);
    function place(items,x,y,w,h,index) {
      if(items.length===1){
        const [name,value]=items[0];
        mark(graph,'rect',{x,y,width:w,height:h,fill:color(index),'fill-opacity':.86,stroke:'var(--paper)'},name+' '+number(value));
        if(w>72 && h>32) {
          const text={'text-anchor':'middle',style:'fill:white'};
          graph.append(svgText(name,x+w/2,y+h/2-3,text),svgText(number(value),x+w/2,y+h/2+12,text));
        }
        return;
      }
      const part=total(items.map(r=>r[1]));
      let split=1;
      while(split<items.length-1 && total(items.slice(0,split).map(r=>r[1]))<part/2)split++;
      const first=items.slice(0,split),rest=items.slice(split),ratio=total(first.map(r=>r[1]))/part;
      if(w>=h){
        place(first,x,y,w*ratio,h,index);place(rest,x+w*ratio,y,w*(1-ratio),h,index+split);
      }else{
        place(first,x,y,w,h*ratio,index);place(rest,x,y+h*ratio,w,h*(1-ratio),index+split);
      }
    }
    place(rows,0,0,730,340,0);
    const box=element('div');
    box.append(graph,table(['类别','数量'],rows));
    return box;
  }

  function paired(rows, labels, mode) {
    rows=rows.filter(r=>r.slice(1).every(Number.isFinite));
    if(!rows.length)return missing();
    const max=Math.max(1,...rows.flatMap(r=>r.slice(1)));
    const graph=svg('',750,mode==='slope'?325:60+rows.length*28);
    if(mode==='slope'){
      graph.append(svgText(labels[0],195,26,{'text-anchor':'middle'}),svgText(labels[1],555,26,{'text-anchor':'middle'}));
      for(const [i,[name,a,b]] of rows.entries()){
        const yA=265-a/max*198,yB=265-b/max*198;
        mark(graph,'line',{x1:195,x2:555,y1:yA,y2:yB,stroke:color(i),'stroke-width':2.5},name);
        for(const [x,y,v] of [[195,yA,a],[555,yB,b]])mark(graph,'circle',{cx:x,cy:y,r:4,fill:color(i)},name+' '+number(v));
        graph.append(svgText(name+' '+number(a)+'%',184,yA+4,{'text-anchor':'end'}),svgText(number(b)+'%',566,yB+4));
      }
    } else {
      const scale=ticks(0,max), x=v=>182+515*v/scale.at(-1);
      legend(graph,labels,182,17,['#a6bcc9',color(1)]);
      scale.forEach(v=>{
        mark(graph,'line',{x1:x(v),x2:x(v),y1:27,y2:28+28*rows.length,stroke:'var(--line)'});
        graph.append(svgText(number(v),x(v),46+28*rows.length,{'text-anchor':'middle'}));
      });
      for(const [i,[name,a,b]] of rows.entries()){
        const y=40+i*28,xA=x(a),xB=x(b);
        graph.append(svgText(name,4,y+4));
        mark(graph,'line',{x1:xA,x2:xB,y1:y,y2:y,stroke:'var(--muted)','stroke-width':2});
        mark(graph,'circle',{cx:xA,cy:y,r:5,fill:'#a6bcc9'},labels[0]+' '+number(a));
        mark(graph,'circle',{cx:xB,cy:y,r:5,fill:color(1)},labels[1]+' '+number(b));
      }
    }
    const box=element('div');
    box.append(graph,table(['类别',...labels],rows));
    return box;
  }

  function radial(rows, labels, radar=false) {
    if(!rows.length || !labels.length)return missing();
    const graph=svg('',690,350);
    const max=Math.max(1,...rows.flatMap(r=>r.slice(1)).filter(Number.isFinite));
    const cx=345,cy=177,radius=118;
    const coords=(i,length)=>[cx+length*Math.sin(i*2*Math.PI/labels.length),cy-length*Math.cos(i*2*Math.PI/labels.length)];
    if(radar)legend(graph,rows.map(r=>r[0]),32,332);
    const min=radar?0:Math.min(0,...rows[0].slice(1).filter(Number.isFinite)), baseline=-min/(max-min)*radius;
    for(const part of [.25,.5,.75,1]){
      mark(graph,'circle',{cx,cy,r:radius*part,fill:'none',stroke:'var(--line)'});
      graph.append(svgText(number(min+(max-min)*part)+(radar?'%':''),cx+6,cy-radius*part-2));
    }
    for(const [i,name] of labels.entries()){
      const [x,y]=coords(i,radius+19);
      graph.append(svgText(name,x,y+4,{'text-anchor':'middle'}));
      const [gx,gy]=coords(i,radius);
      mark(graph,'line',{x1:cx,x2:gx,y1:cy,y2:gy,stroke:'var(--line)'});
    }
    if(radar){
      rows.forEach(([name,...values],i)=>mark(graph,'polygon',{points:values.map((v,j)=>coords(j,Number.isFinite(v)?v/max*radius:0)).join(' '),
        fill:color(i),'fill-opacity':.09,stroke:color(i),'stroke-width':2},name));
    }else{
      rows[0].slice(1).forEach((value,i)=>{
        if(!Number.isFinite(value))return;
        const end=(value-min)/(max-min)*radius;
        if(end===baseline)return;
        const outer=Math.max(end,baseline),inner=Math.min(end,baseline);
        const a=coords(i-.43,outer),b=coords(i+.43,outer),c=coords(i+.43,inner),d=coords(i-.43,inner);
        mark(graph,'path',{d:`M ${a.join(' ')} A ${outer} ${outer} 0 0 1 ${b.join(' ')} L ${c.join(' ')} ${inner?`A ${inner} ${inner} 0 0 0 ${d.join(' ')}`:''} Z`,
          fill:value<0?color(3):heatPaint(value,max),stroke:'#fff','stroke-width':.45},String(i).padStart(2,'0')+':00 · '+number(value)+' 次／小时');
      });
    }
    const box=element('div');
    box.append(graph,table(['类别',...labels],rows));
    return box;
  }

  function sankey(subjects, formats, rows) {
    const links=rows.flatMap(([name,...values],i)=>values.flatMap((value,j)=>value>0?[{name,value,i,j}]:[]));
    const sum=total(links.map(x=>x.value));
    if(!sum)return missing();
    const h=385,w=750,scale=260/sum,gap=8;
    const chart=svg('',w,h);
    function nodes(labels, side){
      let y=22;
      return labels.map((label,index)=>{
        const size=total(links.filter(link=>link[side]===index).map(link=>link.value))*scale;
        const x=side==='i'?140:591;
        if(size){
          mark(chart,'rect',{x,y,width:11,height:size,fill:color(index)});
          chart.append(svgText(label,side==='i'?133:610,y+Math.max(8,size/2),
            {'text-anchor':side==='i'?'end':'start'}));
        }
        const start=y;
        y+=size+gap;
        return start;
      });
    }
    const left=nodes(subjects,'i'), right=nodes(formats,'j');
    for(const {i,j,value,name} of links) {
      const size=value*scale,a=left[i]+size/2,b=right[j]+size/2;
      mark(chart,'path',{d:`M151 ${a} C345 ${a} 399 ${b} 591 ${b}`,fill:'none',stroke:color(i),
        'stroke-width':size,'stroke-opacity':.4},name+' → '+formats[j]+' '+number(value));
      left[i]+=size;right[j]+=size;
    }
    const result=element('div');
    result.append(chart,table(['科目',...formats],rows));
    return result;
  }

  function distribution(groups, mode) {
    const values=groups.flatMap(([,ns])=>ns);
    if(!values.length)return missing();
    const graph=svg('',750,310),l=65,r=711,t=48,b=256;
    if(mode==='ecdf'){
      const good=values.filter(v=>v>0);
      if(!good.length)return missing();
      const first=10**Math.floor(Math.log10(Math.min(...good))), last=10**Math.max(Math.log10(first)+1,Math.ceil(Math.log10(Math.max(...good))));
      const x=v=>l+(r-l)*Math.log(v/first)/Math.log(last/first);
      for(let n=first;n<=last;n*=10){
        for(const v of [n,2*n,5*n].filter(v=>v<=last)){
          mark(graph,'line',{x1:x(v),x2:x(v),y1:t,y2:b,stroke:'var(--line)'});
          graph.append(svgText(number(v),x(v),b+18,{'text-anchor':'middle'}));
        }
      }
      for(const part of [0,.25,.5,.75,1]){
        const y=b-(b-t)*part;
        mark(graph,'line',{x1:l,x2:r,y1:y,y2:y,stroke:'var(--line)'});
        graph.append(svgText(number(part*100)+'%',l-7,y+4,{'text-anchor':'end'}));
      }
      legend(graph,groups.map(([label,ns])=>(({schedule:'定时',workflow_dispatch:'手动',push:'推送'})[label]||label)+' n='+ns.filter(n=>n>0).length),l,22);
      for(const [i,[label,ns]] of groups.entries()){
        const sorted=ns.filter(n=>n>0).sort((a,b)=>a-b);
        if(!sorted.length)continue;
        const points=[[l,b]];
        sorted.forEach((n,j)=>points.push([x(n),b-(b-t)*j/sorted.length],[x(n),b-(b-t)*(j+1)/sorted.length]));
        points.push([r,t]);
        mark(graph,'polyline',{points:points.join(' '),stroke:color(i),'stroke-width':1.8,fill:'none'},label);
      }
      graph.append(svgText('成功运行耗时（秒，对数刻度）',(l+r)/2,294,{'text-anchor':'middle'}));
    }else{
      const scale=ticks(Math.min(0,...values),Math.max(1,...values));
      const span=scale.at(-1)-scale[0], y=v=>b-(b-t)*(v-scale[0])/span;
      const step=(r-l)/groups.length;
      graph.append(svgText('估算下载（次／小时）',l,25,{class:'atlas-axis-unit'}));
      scale.forEach(v=>{
        mark(graph,'line',{x1:l,x2:r,y1:y(v),y2:y(v),stroke:'var(--line)'});
        graph.append(svgText(number(v),l-7,y(v)+4,{'text-anchor':'end'}));
      });
      groups.forEach(([label,ns],i)=>{
        const x=l+(i+.5)*step, sorted=ns.slice().sort((a,b)=>a-b);
        graph.append(svgText(label,x,b+20,{'text-anchor':'middle'}));
        if(!sorted.length)return;
        const q=f=>{
          const index=(sorted.length-1)*f, lo=Math.floor(index), hi=Math.ceil(index);
          return sorted[lo]+(sorted[hi]-sorted[lo])*(index-lo);
        };
        const band=Math.max(span/85,(q(.75)-q(.25))*.42);
        const densities=Array.from({length:65},(_,j)=>{
          const v=scale[0]+span*j/64;
          return [y(v),total(sorted.map(n=>Math.exp(-.5*((v-n)/band)**2)))];
        });
        const peak=Math.max(...densities.map(row=>row[1]));
        const side=(sign)=>densities.map(([y,density])=>[x+sign*step*.37*density/peak,y]);
        mark(graph,'polygon',{points:[...side(-1),...side(1).reverse()].join(' '),fill:color(0),'fill-opacity':.26,stroke:color(0),'stroke-width':.75},label);
        mark(graph,'line',{x1:x,x2:x,y1:y(q(0)),y2:y(q(1)),stroke:color(0)});
        mark(graph,'rect',{x:x-6,y:y(q(.75)),width:12,height:Math.max(1,y(q(.25))-y(q(.75))),fill:'#fff',stroke:color(0)});
        mark(graph,'line',{x1:x-6,x2:x+6,y1:y(q(.5)),y2:y(q(.5)),stroke:color(0),'stroke-width':1.8});
      });
    }
    const box=element('div');
    box.append(graph,table(['组别','样本数','均值','最小','最大'],groups.map(([label,items])=>[label,items.length,
      items.length?mean(items):null,items.length?Math.min(...items):null,items.length?Math.max(...items):null])));
    return box;
  }

  const downloads=D.history.downloads || {};
  const samples=downloads.samples || {}, assets=downloads.assets || {};
  const slots=(D.download_slots || []).map(slot=>({...slot, byDay:new Map((slot.points||[]).map(p=>[p.day,p]))}));
  const subject=slot=>slot.label.split(' · ')[0];
  const format=slot=>{
    const suffix=slot.id.split('.').at(-1);
    return ({questions:'真题试卷',answers:'答案速查','answer-details':'真题详解',solutions:'真题与详解',syllabus:'考试大纲',anki:'Anki',new:'新版答题卡',old:'旧版答题卡'})[suffix] ||
      (slot.label.includes('做题本')?'做题本':slot.label.includes('笔记')?'笔记':'其他');
  };
  const timeline=clock.downloadTimeline(samples,assets);
  const completeSnapshots=Object.entries(samples)
    .map(([time,sample])=>[Date.parse(time),sample])
    .filter(([time,sample])=>Number.isFinite(time)&&Number.isFinite(sample?.total)&&
      Number.isFinite(sample.apkg)&&sample.apkg>=0&&sample.total>=sample.apkg&&sample.releases)
    .sort(([a],[b])=>a-b);
  const fullSamples=new Map(completeSnapshots.map(([time,sample])=>[clock.beijingDay(time),sample]));
  const tallies=[
    new Map([...fullSamples].map(([date,sample])=>[date,sample.total-sample.apkg])),
    new Map([...fullSamples].map(([date,sample])=>[date,sample.apkg]))
  ];
  const examIDs=['math1','math2','math3','politics','cs408','management199','economics396','english1','english2'];
  const examForms=['真题试卷','答案速查','真题详解','真题与详解','Anki','考试大纲','做题本'];
  const historyStars=D.history.stars_beijing||{};
  let native={events:[],runs:[],commits:[]};

  function context() {
    const span=Number(period.value);
    const days=Array.from({length:span},(_,i)=>clock.beijingDay(Date.parse(closed)-(span-1-i)*dayLength));
    const valid=new Set(days);
    const end=days.at(-1);
    const sumSlot=(list,date,key)=>{
      const counts=list.map(slot=>slot.byDay.get(date)?.[key]).filter(Number.isFinite);
      return counts.length ? total(counts) : null;
    };
    const latestSlot=slot=>(slot.points||[]).filter(p=>p.day<=end&&Number.isFinite(p.total)).at(-1)?.total;
    const usable=slots.filter(slot=>Number.isFinite(latestSlot(slot)));
    const subjects=group(usable,subject);
    const formats=group(usable,format);
    const rankings=(groups,key)=>ordered([...groups].map(([name,list])=>[name,key==='total'?total(list.map(latestSlot)):sumSlot(list,end,key)]));
    const subjectNames=examIDs.flatMap(id=>{const slot=usable.find(s=>s.id.startsWith(id+'.'));return slot?[subject(slot)]:[];});
    const formNames=examForms;
    const typeMatrix=subjectNames.map(name=>[name,...formNames.map(type=>{
      const matches=subjects.get(name).filter(slot=>format(slot)===type);
      return matches.length?total(matches.map(latestSlot)):null;
    })]);
    const change=(series,date)=>series.has(date)&&series.has(clock.previousDay(date))?series.get(date)-series.get(clock.previousDay(date)):null;
    const hourlyByDay=new Map();
    for(let i=1;i<timeline.length;i++){
      const from=timeline[i-1],to=timeline[i],elapsed=to.time-from.time;
      if(elapsed<=0||elapsed>8*hour)continue;
      for(let cursor=from.time;cursor<to.time;){
        const endTime=Math.min(to.time,(Math.floor(cursor/hour)+1)*hour);
        const date=clock.beijingDay(cursor), index=(new Date(cursor).getUTCHours()+8)%24;
        if(valid.has(date)){
          if(!hourlyByDay.has(date))hourlyByDay.set(date,Array(24).fill(null));
          const row=hourlyByDay.get(date);
          row[index]=(row[index]??0)+(to.count-from.count)*(endTime-cursor)/elapsed;
        }
        cursor=endTime;
      }
    }
    const hours=Array.from({length:24},(_,i)=>String(i).padStart(2,'0')+':00');
    const hourRows=days.map(date=>[date,hourlyByDay.get(date)??Array(24).fill(null)]);
    const hourAverages=hours.map((_,i)=> {
      const values=hourRows.map(([,row])=>row[i]).filter(Number.isFinite);
      return values.length?mean(values):null;
    });
    function fourHours(){
      return Array.from({length:6},(_,i)=>{
        const label=hours[i*4].slice(0,2)+'–'+String(i*4+4).padStart(2,'0');
        const values=hourRows.map(([,row])=>row.slice(i*4,i*4+4)).filter(row=>row.every(Number.isFinite)).map(total);
        return [label,values];
      });
    }
    const StarCount=date=>beijingStars[date]??historyStars[date]?.count;
    const starChange=date=>Number.isFinite(StarCount(date))&&Number.isFinite(StarCount(clock.previousDay(date)))?
      StarCount(date)-StarCount(clock.previousDay(date)):null;
    const events=native.events.filter(time=>valid.has(clock.beijingDay(time*1000)));
    const shortTraffic=(D.history.views||{});
    const utcDays=lastTraffic ? Array.from({length:span},(_,i)=>new Date(Date.parse(lastTraffic)-(span-1-i)*dayLength).toISOString().slice(0,10)) : [];
    const popular=kind=>Object.entries(D.history.popular_traffic?.[kind]||{}).sort(([a],[b])=>Date.parse(a)-Date.parse(b));
    const references=popular('referrers'), latestRef=references.at(-1)?.[1]||[];
    const paths=popular('paths').at(-1)?.[1]||[];
    const versions=group(usable.filter(s=>s.id.startsWith('sheet.')),s=>s.id.split('.').slice(0,-1).join('.'));
    const pairs=[...versions.values()].flatMap(list=>{
      const old=list.find(s=>s.id.endsWith('.old')), fresh=list.find(s=>s.id.endsWith('.new'));
      return old&&fresh?[[subject(old),latestSlot(old),latestSlot(fresh)]]:[];
    });
    const work=group(usable.filter(s=>format(s)==='做题本'),s=>s.id.split('.').at(-1));
    const workLabels=[...work.keys()];
    const workName=id=>({'a4-adaptive':'A4 动态留白','a4-2':'A4 两题','a4-3':'A4 三题','a5-1':'A5 一题'})[id]||id;
    const runs=native.runs.filter(r=>valid.has(clock.beijingDay(r.time*1000))).sort((a,b)=>a.time-b.time);
    const git=group(native.commits.filter(r=>valid.has(clock.beijingDay(r.time*1000))),r=>clock.beijingDay(r.time*1000));
    return {days,span,valid,end,sumSlot,latestSlot,usable,subjects,formats,rankings,subjectNames,formNames,typeMatrix,
      change,hours,hourRows,hourAverages,fourHours,StarCount,starChange,events,shortTraffic,utcDays,references,latestRef,paths,
      pairs,work,workLabels,workName,runs,git};
  }

  const counts=['PDF','Anki'];
  const modelPanel=element('section',{id:'desktop-intraday-downloads'});
  const downloadsByDay=group(completeSnapshots,([time])=>clock.beijingDay(time));
  const dates=[...downloadsByDay.keys()].reverse();
  const downloadDate=element('select',{'aria-label':'日内下载日期'});
  for(const date of dates)downloadDate.append(element('option',{value:date},date));
  const dateLabel=element('label',{},'日期 ');
  dateLabel.append(downloadDate);
  const downloadControls=element('div',{class:'controls'});
  downloadControls.append(element('h2',{},'PDF 与 Anki 日内累计下载'),dateLabel);
  const downloadNote=element('p',{class:'hint'});
  const downloadChart=element('div');
  modelPanel.append(downloadControls,downloadNote,downloadChart);
  main.querySelector('#project-summary')?.after(modelPanel);

  function drawIntradayDownloads() {
    clearPin();
    const selected=downloadDate.value;
    const rows=(downloadsByDay.get(selected)||[]).map(([time,{total,apkg}])=>
      [new Date(time+8*hour).toISOString().slice(11,19),total-apkg,apkg]);
    downloadNote.textContent=rows.length
      ? `北京时间 · ${rows.length} 次采集 · ${rows[0][0]} 至 ${rows.at(-1)[0]}${rows.length===1?' · 只有一个采集点':''}`
      : '暂无完整的发行下载快照。';
    const chart=axes(rows,counts,'area','累计下载（次）',counts.map((_,i)=>color(i)),true);
    chart.querySelector('svg')?.setAttribute('aria-label',selected+' PDF 与 Anki 日内累计下载');
    downloadChart.replaceChildren(chart);
  }
  const downloadDateKey='star-roster-intraday-download-date';
  try {
    const restored=sessionStorage.getItem(downloadDateKey);
    if(dates.includes(restored))downloadDate.value=restored;
  } catch {}
  dateLabel.hidden=!dates.length;
  downloadDate.addEventListener('change',()=>{
    try { sessionStorage.setItem(downloadDateKey,downloadDate.value); } catch {}
    drawIntradayDownloads();
  });
  drawIntradayDownloads();
  const latestCounts=Object.entries(samples).sort(([a],[b])=>Date.parse(a)-Date.parse(b)).at(-1)?.[1]?.counts||{};
  const windowNote='GitHub 来源与热门内容每日更新，官方未公布固定更新时间。榜单为近 14 天滚动结果。';
  const intervalNote='按相邻采样与小时的重叠比例分配，超过 8 小时的缺口留空。时区为北京时间。';
  const pairedLabels=['旧版','新版'];
  const dayRows=(c,fn)=>c.days.map(date=>[date,...fn(date)]);
  const downloadsByDate=(c,fn)=>dayRows(c,date=>tallies.map(series=>fn(series,date)));
  function trimLeadingEmptyRows(rows) {
    const first=rows.findIndex(([, ...values])=>values.some(Number.isFinite));
    return first<0?[]:rows.slice(first);
  }
  const downloadChartRows=(c,read)=>trimLeadingEmptyRows(downloadsByDate(c,read));
  const selectedCounts=c=>ordered(c.usable.map(s=>[s.label,c.latestSlot(s)]));
  const topAsBars=(rows, label)=>bars(rows.slice(0,12),['类别',label]);
  const latestAnki=c=>c.usable.filter(s=>format(s)==='Anki').map(slot=>{
    const current=Object.entries(latestCounts).filter(([id])=>slot.asset_ids.includes(id))
      .sort(([a],[b])=>Number(b)-Number(a))[0];
    const book=(D.books||[]).find(item=>item.tag===slot.release && item.asset===assets[current?.[0]]?.[1]);
    return [slot.label,c.latestSlot(slot),current?.[1],Number.isFinite(book?.bytes)?book.bytes/1048576:null,book?.cards];
  });
  const weekdayLabels=['一','二','三','四','五','六','日'];
  const weekdays=events=>weekdayLabels.map((name,i)=>['周'+name,events.filter(t=>
    (new Date(clock.beijingDay(t*1000)).getUTCDay()+6)%7===i).length]);
  const shortRef=(c)=>new Map(c.references.flatMap(([time,rows])=>{
    const date=new Date(time).toISOString().slice(0,10);
    return lastTraffic&&date<=lastTraffic?[[date,rows]]:[];
  }));
  function calendar(rows){
    const offset=(new Date(rows[0][0]).getUTCDay()+6)%7;
    const weeks=Math.ceil((rows.length+offset)/7), cell=93, rowHeight=44;
    const max=Math.max(1,...rows.map(r=>r[1]).filter(Number.isFinite));
    const graph=svg('',710,53+weeks*rowHeight);
    weekdayLabels.forEach((name,i)=>graph.append(svgText('周'+name,28+cell*(i+.5),19,{'text-anchor':'middle'})));
    rows.forEach(([date,value],i)=>{
      const x=28+cell*((i+offset)%7),y=28+Math.floor((i+offset)/7)*rowHeight;
      const ink={style:value/max>.58?'fill:white':''};
      mark(graph,'rect',{x,y,width:cell-2,height:rowHeight-2,fill:heatPaint(value,max)},date+' · '+number(value));
      graph.append(svgText(dayLabel(date),x+5,y+14,ink),svgText(number(value),x+cell/2,y+30,{'text-anchor':'middle',...ink}));
    });
    legend(graph,['缺失','0',number(max/2),number(max)],28,45+weeks*rowHeight,['#eef2f5',heatPaint(0,max),heatPaint(max/2,max),heatPaint(max,max)]);
    const box=element('div');
    box.append(graph,table(['日期','每日下载净增（次）'],rows));
    return box;
  }

  function waterfalls(c){
    const selected=c.days.flatMap(date=>fullSamples.has(date)?[[date,fullSamples.get(date)]]:[]);
    if(selected.length<2)return missing();
    const [firstDate,first]=selected[0], [lastDate,last]=selected.at(-1);
    const names={'math-exams':'数学','politics-exams':'政治','english-exams':'英语','cs408-exams':'408',
      'management199-exams':'管综','economics396-exams':'经综','answer-sheets':'答题卡'};
    const changes=ordered(Object.entries(names).flatMap(([tag,label])=>{
      const a=first.releases[tag]?.release_downloads??0,b=last.releases[tag]?.release_downloads??0;
      return b!==a?[[label,b-a]]:[];
    }));
    const other=last.total-first.total-total(changes.map(([,v])=>v));
    if(other)changes.push(['其他',other]);
    const rows=[[dayLabel(firstDate),first.total],...changes,[dayLabel(lastDate),last.total]];
    let level=first.total;
    const ranges=[[0,first.total],...changes.map(([,v])=>{const from=level;level+=v;return [from,level];}),[0,last.total]];
    const scale=ticks(Math.min(0,...ranges.flat()),Math.max(1,...ranges.flat()));
    const graph=svg('',750,310), step=650/rows.length, y=v=>249-(v-scale[0])/(scale.at(-1)-scale[0])*206;
    graph.append(svgText('累计下载（次）',64,24,{class:'atlas-axis-unit'}));
    scale.forEach(v=>{
      mark(graph,'line',{x1:61,x2:716,y1:y(v),y2:y(v),stroke:'var(--line)'});
      graph.append(svgText(number(v),54,y(v)+4,{'text-anchor':'end'}));
    });
    rows.forEach(([label,value],i)=>{
      const x=66+step*(i+.5),[from,to]=ranges[i], endpoint=i===0||i===rows.length-1;
      if(i)mark(graph,'line',{x1:x-step*.7,x2:x-step*.3,y1:y(ranges[i-1][1]),y2:y(ranges[i-1][1]),stroke:'#a6bcc9','stroke-dasharray':'3 3'});
      mark(graph,'rect',{x:x-step*.3,y:y(Math.max(from,to)),width:step*.6,height:Math.abs(y(from)-y(to)),fill:color(endpoint?0:value>=0?1:3)},label+' · '+number(value));
      graph.append(svgText(label,x,273,{'text-anchor':'middle'}),svgText((!endpoint&&value>0?'+':'')+number(value),x,y(Math.max(from,to))-6,{'text-anchor':'middle'}));
    });
    const box=element('div');
    box.append(graph,table(['统计日／发行版','累计值／增量（次）'],rows));
    return box;
  }

  function runControl(c) {
    const rows=timeline.slice(1).flatMap((sample,i)=>c.valid.has(clock.beijingDay(sample.time))
      ?[[sample.time,(sample.time-timeline[i].time)/hour]]:[]);
    if(!rows.length)return missing();
    const values=rows.map(row=>row[1]).sort((a,b)=>a-b);
    const median=(values[Math.floor((values.length-1)/2)]+values[Math.floor(values.length/2)])/2;
    const graph=svg('',750,310), l=61,r=711,t=47,b=249;
    const yTicks=ticks(0,Math.max(4,...values));
    const xTicks=ticks(0,rows.length,5);
    const x=n=>l+(r-l)*n/xTicks.at(-1);
    const y=v=>b-(b-t)*v/yTicks.at(-1);
    legend(graph,['4 小时参考线','中位数 '+number(median)+' 小时'],l,23,[color(3),color(1)]);
    graph.append(svgText('间隔（小时）',l,40));
    yTicks.forEach(v=>{
      mark(graph,'line',{x1:l,x2:r,y1:y(v),y2:y(v),stroke:'var(--line)'});
      graph.append(svgText(number(v),l-6,y(v)+4,{'text-anchor':'end'}));
    });
    xTicks.forEach(v=>graph.append(svgText(number(v),x(v),b+19,{'text-anchor':'middle'})));
    for(const [value,paint,dash] of [[4,color(3),'5 3'],[median,color(1),'2 3']])
      mark(graph,'line',{x1:l,x2:r,y1:y(value),y2:y(value),stroke:paint,'stroke-dasharray':dash});
    rows.forEach(([timestamp, gap],i)=>mark(graph,'circle',{cx:x(i+1),cy:y(gap),r:2.7,fill:color(gap>4?3:0),'fill-opacity':.68},
      clock.beijingDay(timestamp)+' · '+number(gap)+' 小时'));
    graph.append(svgText('相邻采样序号',(l+r)/2,b+42,{'text-anchor':'middle'}));
    const box=element('div');
    box.append(graph,table(['相邻采样序号','日期（北京时间）','间隔（小时）'],rows.map(([timestamp,gap],i)=>[i+1,clock.beijingDay(timestamp),gap])));
    return box;
  }

  function mosaic(referrers) {
    const groups=new Map([['GitHub',[0,0]],['项目站点',[0,0]],['搜索引擎',[0,0]],['其他',[0,0]]]);
    for(const {referrer,count,uniques} of referrers){
      const host=referrer.toLowerCase();
      const key=host==='github.com'?'GitHub':host==='chnragdoll.github.io'?'项目站点':/google|bing|baidu|duckduckgo|yahoo/.test(host)?'搜索引擎':'其他';
      const row=groups.get(key);row[0]+=count;row[1]+=uniques;
    }
    const full=total([...groups.values()].map(([n])=>n));
    if(!full)return missing();
    const graph=svg('',750,310);
    legend(graph,['UV / PV','其余浏览'],60,23,[color(1),'#e5edf2']);
    const groupColors=new Map([['GitHub',color(0)],['项目站点',color(1)],['搜索引擎',color(6)],['其他',color(2)]]);
    let x=60;
    for(const [name,[pv,uv]] of groups){
      if(!pv)continue;
      const width=650*pv/full, height=196*Math.min(1,uv/pv);
      mark(graph,'rect',{x,y:46,width,height:196,fill:'#e5edf2',stroke:'#fff'},name+' · PV '+number(pv)+' · UV '+number(uv));
      mark(graph,'rect',{x,y:242-height,width,height,fill:groupColors.get(name),stroke:'#fff'},name+' · '+number(100*uv/pv)+'%');
      if(width>55){
        const center=x+width/2, dy=242-height/2, text={'text-anchor':'middle',style:'fill:white'};
        graph.append(svgText(name,center,dy-12,text),svgText(number(pv)+' PV',center,dy+3,text),svgText(number(uv)+' UV',center,dy+18,text));
      }
      x+=width;
    }
    graph.append(svgText('榜单 PV 份额（列宽）',385,286,{'text-anchor':'middle'}));
    const box=element('div');
    box.append(graph,table(['渠道','PV','UV 合计','UV / PV（%）'],[...groups].map(([name,[pv,uv]])=>[name,pv,uv,pv?100*uv/pv:null])));
    return box;
  }

  function eventPoints(c) {
    if(!c.events.length)return missing();
    const graph=svg('',750,333),l=78,r=714,t=32,b=272;
    const dateIndex=new Map(c.days.map((date,i)=>[date,i]));
    const y=date=>t+(b-t)*dateIndex.get(date)/Math.max(1,c.days.length-1);
    const x=h=>l+(r-l)*h/24;
    const step=Math.ceil(c.days.length/8);
    c.days.forEach((date,i)=>{
      if(i%step!==0&&i!==c.days.length-1)return;
      const py=y(date);
      mark(graph,'line',{x1:l,x2:r,y1:py,y2:py,stroke:'var(--line)'});
      graph.append(svgText(dayLabel(date),l-8,py+4,{'text-anchor':'end'}));
    });
    for(let h=0;h<=24;h+=3){
      mark(graph,'line',{x1:x(h),x2:x(h),y1:t,y2:b,stroke:'var(--line)'});
      graph.append(svgText(String(h).padStart(2,'0')+':00',x(h),b+22,{'text-anchor':'middle'}));
    }
    graph.append(svgText('加星时间（北京时间）',(l+r)/2,317,{'text-anchor':'middle'}));
    const rows=c.events.slice().sort((a,b)=>a-b).map(timestamp=>{
      const date=clock.beijingDay(timestamp*1000);
      const time=new Date((timestamp+8*3600)*1000), hour=time.getUTCHours()+time.getUTCMinutes()/60+time.getUTCSeconds()/3600;
      const label=time.toISOString().slice(11,19);
      mark(graph,'circle',{cx:x(hour),cy:y(date),r:3.7,fill:color(0),'fill-opacity':.7},date+' '+label);
      return [date,label];
    });
    const box=element('div');
    box.append(graph,table(['日期','时间（北京时间）'],rows));
    return box;
  }

  function stripChart(c) {
    const types=examForms.filter(type=>type!=='做题本');
    const values=types.map(type=>c.subjectNames.flatMap(name=>{
      const matching=c.subjects.get(name).filter(slot=>format(slot)===type);
      return matching.length?[[name,total(matching.map(c.latestSlot))]]:[];
    }));
    if(!values.some(items=>items.length))return missing();
    const scale=ticks(0,Math.max(1,...values.flat().map(r=>r[1])));
    const x=value=>107+603*value/scale.at(-1);
    const graph=svg('',750,319);
    scale.forEach(v=>{
      mark(graph,'line',{x1:x(v),x2:x(v),y1:29,y2:268,stroke:'var(--line)'});
      graph.append(svgText(number(v),x(v),288,{'text-anchor':'middle'}));
    });
    const rows=[];
    values.forEach((items,i)=>{
      const y=43+i*40;
      graph.append(svgText(types[i],99,y+4,{'text-anchor':'end'}));
      items.forEach(([name,v],j)=>{
        mark(graph,'circle',{cx:x(v),cy:y+((j%5)-2)*3,r:3.7,fill:color(c.subjectNames.indexOf(name)),'fill-opacity':.8},name+' · '+number(v));
        rows.push([types[i],name,v]);
      });
      if(!items.length)return;
      const counts=items.map(([,v])=>v).sort((a,b)=>a-b);
      const mx=x((counts[Math.floor((counts.length-1)/2)]+counts[Math.floor(counts.length/2)])/2);
      mark(graph,'polygon',{points:[[mx,y-5],[mx+5,y],[mx,y+5],[mx-5,y]].join(' '),fill:'#163348'},'中位数');
    });
    graph.append(svgText('累计下载（次）',410,309,{'text-anchor':'middle'}));
    const box=element('div');
    box.append(graph,table(['资料形式','科目','累计下载'],rows));
    return box;
  }

  const catalogue=[
    ['下载规模与时段',[
      ['PDF 与 Anki 累计下载 · 堆积面积图',c=>axes(downloadChartRows(c,(s,d)=>s.get(d)),counts,'area','累计下载（次）'),'采用每日最后一份完整发行下载快照。'],
      ['PDF 与 Anki 每日下载 · 堆积柱状图',c=>axes(downloadChartRows(c,c.change),counts,'stack','每日下载净增（次）')],
      ['日期 × 时段下载热力图',c=>matrix(c.hours.map(hour=>hour.slice(0,2)),c.hourRows.filter(([,values])=>values.some(Number.isFinite)).map(([date,values])=>[dayLabel(date),...values]),'日期与时段下载热力图',true),intervalNote],
      ['四小时时段平均下载',c=>{
        const rows=c.fourHours().map(([n,values])=>[n,values.length?mean(values)/4:null]);
        return axes(rows,['时段均值'],'bar','估算净增（次／小时）');
      },intervalNote],
      ['每日下载日历热力图',c=>calendar(downloadsByDate(c,c.change).map(([d,a,b])=>[d,a===null&&b===null?null:(a||0)+(b||0)]))],
      ['累计下载增长瀑布图',waterfalls],
      ['下载时钟 · 极坐标图',c=>radial([['下载',...c.hourAverages]],c.hours.map((t,i)=>i%3?'':t)),intervalNote],
      ['各时段样本波动 · 小提琴与箱线图',c=>distribution(c.fourHours().map(([label,values])=>[label,values.map(v=>v/4)]),'violin'),intervalNote]
    ]],
    ['科目与资料形式',[
      ['各科目累计下载排名',c=>topAsBars(c.rankings(c.subjects,'total'),'累计下载')],
      ['各科目单日下载增量排名',c=>topAsBars(c.rankings(c.subjects,'change'),'当日增量')],
      ['各科目每日下载增量热力图',c=>matrix(c.days.slice(-14).map(dayLabel),
        c.subjectNames.map(s=>[s,...c.days.slice(-14).map(d=>c.sumSlot(c.subjects.get(s),d,'change'))]),'科目与日期')],
      ['重点科目近期下载趋势',c=>axes(dayRows(c,d=>c.subjectNames.slice(0,6).map(s=>c.sumSlot(c.subjects.get(s),d,'change'))),c.subjectNames.slice(0,6))],
      ['资料形式累计下载排名',c=>bars(c.rankings(c.formats,'total'),['形式','累计下载'])],
      ['资料形式单日下载排名',c=>bars(c.rankings(c.formats,'change'),['形式','当日增量'])],
      ['科目 × 资料形式矩阵',c=>matrix(c.formNames,c.typeMatrix,'科目与资料形式')],
      ['各科 Anki 相对试卷下载占比',c=>axes(c.typeMatrix.map(row=>{
        const baseline=row[1],anki=row[1+c.formNames.indexOf('Anki')];
        return [row[0],baseline>0&&Number.isFinite(anki)?100*anki/baseline:null];
      }),['Anki ÷ 试卷'],'bar','Anki ÷ 试卷（%）',[color(1)])],
      ['科目下载份额 · 矩形树图',c=>treemap(c.rankings(c.subjects,'total'))],
      ['下载栏目集中度 · 帕累托图',c=>pareto(selectedCounts(c))],
      ['科目下载名次 · 排名轨迹图',c=>{
        const names=c.subjectNames;
        const rows=c.days.slice(-7).map(d=>{
          const ranking=ordered(names.map(n=>[n,c.sumSlot(c.subjects.get(n),d,'change')]).filter(r=>r[1]!==null));
          return [d,...names.map(n=>{const item=ranking.find(([label])=>label===n);return item?1+ranking.filter(r=>r[1]>item[1]).length:null;})];
        });
        return axes(rows,names,'rank');
      }],
      ['科目累计、近期增量与增长率 · 气泡图',c=>scatter(c.subjectNames.map(name=>{
        const slots=c.subjects.get(name), value=total(slots.map(c.latestSlot));
        const changes=c.days.slice(-7).map(date=>c.sumSlot(slots,date,'change'));
        const gain=changes.every(Number.isFinite)?total(changes):null;
        return [name,value,gain,gain!==null&&value>gain?100*gain/(value-gain):null];
      }),'累计下载（次）','近七天净增（次）',true)],
      ['科目与资料形式 · 桑基图',c=>sankey(c.subjectNames,c.formNames,c.typeMatrix)],
      ['重点科目资料分布 · 雷达图',c=>radial(c.typeMatrix.filter(([name,baseline])=>/^数学[一二三]$/.test(name)&&baseline>0)
        .map(([name,baseline,...values])=>[name,...values.map(v=>v===null?null:100*v/baseline)]),c.formNames.slice(1),true),'没有该资料形式的项目保留为 —，图上取轴心。']
    ]],
    ['做题本、答题卡与单品',[
      ['做题本版式累计比较',c=>bars(c.workLabels.map(id=>[c.workName(id),total(c.work.get(id).map(c.latestSlot))]))],
      ['做题本版式每日下载构成',c=>{
        const rows=dayRows(c,d=>c.workLabels.map(id=>c.sumSlot(c.work.get(id),d,'change')));
        return axes(trimLeadingEmptyRows(rows),c.workLabels.map(c.workName),'stack');
      }],
      ['新旧答题卡配对汇总',c=>c.pairs.length?bars([['可配对科目',total(c.pairs.map(r=>r[1])),total(c.pairs.map(r=>r[2]))]],['范围',...pairedLabels]):missing()],
      ['Anki 卡包生命周期累计排名',c=>topAsBars(ordered(latestAnki(c).map(([n,v])=>[n,v])),'累计下载')],
      ['下载量最高的单品',c=>topAsBars(selectedCounts(c),'累计下载')],
      ['新旧答题卡逐科比较 · 哑铃图',c=>paired(c.pairs.slice(0,16),pairedLabels,'dumbbell')],
      ['做题本版式份额变化 · 斜率图',c=>{
        const firstDate=c.days.at(-5),lastDate=c.end;
        const window=date=>c.workLabels.map(id=>c.sumSlot(c.work.get(id),date,'total'));
        const first=window(firstDate), last=window(lastDate), a=total(first), b=total(last);
        return a&&b?paired(c.workLabels.map((id,i)=>[c.workName(id),first[i]===null?null:100*first[i]/a,last[i]===null?null:100*last[i]/b]),[dayLabel(firstDate)+' 累计占比 %',dayLabel(lastDate)+' 累计占比 %'],'slope'):missing();
      }],
      ['Anki 体积、下载与卡片数 · 气泡图',c=>scatter(latestAnki(c).map(([name,,downloads,mb,cards])=>[name,mb,downloads,cards]),
        '当前卡包大小（MiB，对数刻度）','当前附件下载（次）',true,true),'气泡面积随卡片数增加。'],
      ['高需求单品多维比较 · 点图',stripChart]
    ]],
    ['Star',[
      ['累计 Star · 面积趋势',c=>axes(dayRows(c,d=>[c.StarCount(d)]),['累计 Star'],'area')],
      ['Star 每日净增柱状图',c=>axes(dayRows(c,d=>[c.starChange(d)]),['净增'],'bar')],
      ['加星星期分布',c=>c.events.length?bars(weekdays(c.events),['北京时间','可核实的加星事件']):missing()],
      ['加星日期与小时 · 事件点图',eventPoints,'采用当前名单中可核实的加星时间，时间精确到分钟。'],
      ['Star 预测残差 · 茎线图',c=>{
        const rows=dayRows(c,d=>{
          const actual=c.starChange(d), p=D.history.star_forecasts?.[d]?.predicted_change;
          return [Number.isFinite(p)&&Number.isFinite(actual)?actual-p:null];
        });
        return axes(trimLeadingEmptyRows(rows),['实测减预测'],'stem','预测残差（Star）');
      }]
    ]],
    ['流量与渠道',[
      ['GitHub PV 与 UV 趋势',c=>axes(c.utcDays.map(d=>[d,c.shortTraffic[d]?.count,c.shortTraffic[d]?.uniques]),['PV','UV']),'GitHub 日流量按已结束的 UTC 日期。'],
      ['GitHub Clone 与独立克隆趋势',c=>axes(c.utcDays.map(d=>[d,D.history.clones?.[d]?.count,D.history.clones?.[d]?.uniques]),['克隆','独立克隆'])],
      ['引荐网站 PV 与 UV · 分组条形图',c=>bars(c.latestRef.map(a=>[a.referrer,a.count,a.uniques]),['来源','PV','UV']),windowNote],
      ['主要引荐来源滚动趋势',c=>{
        const names=c.latestRef.slice(0,4).map(r=>r.referrer), byDay=shortRef(c);
        const rows=c.utcDays.map(d=>[d,...names.map(n=>byDay.get(d)?.find(r=>r.referrer===n)?.count)]);
        return axes(trimLeadingEmptyRows(rows),names);
      },windowNote],
      ['热门仓库路径访问排名',c=>bars(c.paths.map(r=>[r.title||r.path,r.count,r.uniques]),['路径','PV','UV']),windowNote],
      ['PV 与 UV · 散点图',c=>scatter(c.utcDays.map(d=>[d,c.shortTraffic[d]?.uniques,c.shortTraffic[d]?.count]),'UV（UTC 单日）','PV（UTC 单日）')],
      ['渠道流量份额 · 马赛克图',c=>mosaic(c.latestRef),'按 GitHub 来源榜单汇总，同一访客可能出现在多个来源。']
    ]],
    ['提交与自动化',[
      ['Bot 与非 Bot 提交 · 堆积柱状图',c=>axes(dayRows(c,d=>{
        const rows=c.git.get(d);
        return rows?[rows.filter(r=>r.bot).length,rows.filter(r=>!r.bot).length]:[null,null];
      }),['Bot 署名','其他署名'],'stack'),'使用 App 配置的本地仓库数据。'],
      ['Workflow 事件与结果 · 堆积条形图',c=>bars([...group(c.runs,r=>r.event)].map(([k,rows])=>
        [k,rows.filter(r=>r.outcome==='success').length,rows.filter(r=>r.outcome!=='success').length]),['触发','成功','其他'],true)],
      ['Workflow 耗时经验累积分布 · ECDF',c=>distribution([...group(c.runs.filter(r=>r.outcome==='success'),r=>r.event)].map(([event,runs])=>[event,runs.map(r=>r.duration)]),'ecdf')],
      ['下载快照采样间隔 · 运行序列图',runControl,'相邻下载快照间隔，包含采样中断产生的长间隔。']
    ]]
  ];
  for (const [index,[name]] of catalogue.entries()) {
    const button = element('button', {type:'button'}, name);
    button.addEventListener('click',()=>{
      const group = $('atlas-topic-'+index);
      if (!group) return;
      const target = group.getBoundingClientRect().top + window.scrollY - toolbar.offsetHeight - 8;
      window.scrollTo(0,Math.max(0,target));
      group.querySelector('h3').focus({preventScroll:true});
    });
    navigation.append(button);
  }

  function drawFigure(name, draw, data) {
    const graphic = draw(data);
    const chart = graphic.matches('svg') ? graphic : graphic.querySelector('svg');
    chart?.setAttribute('aria-label',name);
    return graphic;
  }

  let lastRender;
  function render() {
    if (lastRender?.period === period.value && lastRender.native === native) return;
    lastRender = {period:period.value,native};
    const data = context();
    const groups = catalogue.map(([title,figures],index)=>{
      const group = element('div', {class:'atlas-collection',id:'atlas-topic-'+index});
      const grid = element('div', {class:'atlas-grid'});
      group.append(element('h3', {tabindex:'-1'}, title),grid);
      for (const [name,draw,detail] of figures) {
        const card = element('article', {class:'atlas-card'});
        const header = element('div', {class:'atlas-card-head'});
        const expand = element('button', {type:'button','aria-label':name+'，查看大图'}, '放大');
        header.append(element('h4', {}, name),expand);
        const preview = element('div', {class:'atlas-preview'});
        preview.append(drawFigure(name,draw,data));
        card.append(header,preview);
        expand.addEventListener('click',()=>{
          detailTitle.textContent=name;
          detailBody.replaceChildren(element('p', {class:'hint'}, detail||
            '由采样记录生成，缺少可比数据时留空。下载采用北京时间。'),drawFigure(name,draw,data));
          dialog.showModal();
        });
        grid.append(card);
      }
      return group;
    });
    output.replaceChildren(...groups);
  }

  period.addEventListener('change',()=>{
    try { sessionStorage.setItem('star-roster-atlas-period',period.value); } catch {}
    render();
  });
  window.setOperationsAtlasData = data => {
    if (JSON.stringify(native) !== JSON.stringify(data)) native=data;
    render();
  };
})();
