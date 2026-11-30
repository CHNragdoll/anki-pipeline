(() => {
  if (typeof drawChart !== 'function' || typeof D !== 'object') return;

  const style = element('style', {}, `
    .desktop-line { display: block; width: 100%; }
    .desktop-line text { font-size: 12px; }
    .desktop-line [data-label] { cursor: crosshair; }
    .desktop-line [data-label]:focus { outline: none; stroke: var(--blue); stroke-width: 1; }
    .desktop-chart-legend { margin: 8px 0 3px; display: flex; flex-wrap: wrap; gap: 6px 17px; }
    .desktop-chart-legend span { display: inline-flex; align-items: center; gap: 6px; }
    .desktop-chart-legend i { width: 18px; border-top: 2px solid var(--series-color); }
    .desktop-chart-legend i[data-dashed] { border-top-style: dashed; }
    #download-history div.controls:has(#download-change-view) > label,
    #download-files > .legend, #star-trend-key { display: none !important; }
    #summary-charts section { min-width: 0; }
    #summary-charts .readout { display: none; }
    #impact-chart ~ .legend, #star-impact > .legend { display: none; }
    #desktop-referrals select { max-width: 100%; }
    #desktop-referrals .controls label { min-width: 0; }
    #desktop-referrals { margin: 14px 0; }
  `);
  document.head.append(style);

  const line = (x1, y1, x2, y2, attrs) => svgEl('line', {x1, y1, x2, y2, ...attrs});
  const number = new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 1});

  window.drawChart = function (id, days, series, readout, trend, zone = 'UTC', pointNote, reference) {
    const host = $(id);
    host.replaceChildren();
    if (id.startsWith('summary-chart-')) return; // Totals survive in the existing summary and daily table.
    const observed = series.flatMap(item => days.map(date => item.data[date]).filter(Number.isFinite));
    if (!observed.length) {
      host.append(element('p', {class: 'muted'}, '暂无已采集数据'));
      return;
    }
    const width = Math.max(260, host.clientWidth);
    const height = 245, left = 48, right = width - 20, top = 24, bottom = 212;
    const high = Math.max(1, ...observed, ...(trend || []));
    const low = Math.min(0, ...observed, ...(trend || []));
    const step = (high - low) / 4;
    const magnitude = 10 ** Math.floor(Math.log10(step));
    const tick = [1, 2, 2.5, 5, 10].map(n => n * magnitude).find(n => n >= step) || step;
    const minimum = Math.floor(low / tick) * tick, maximum = Math.ceil(high / tick) * tick;
    const x = index => days.length === 1 ? (left + right) / 2 : left + index * (right - left) / (days.length - 1);
    const y = value => bottom - (value - minimum) / (maximum - minimum) * (bottom - top);
    const svg = svgEl('svg', {class: 'desktop-line', viewBox: `0 0 ${width} ${height}`,
      role: 'group', 'aria-label': series.map(item => item.name).join('、')});
    const legend = element('div', {class: 'desktop-chart-legend muted'});
    const addLegend = (name, color, dashed) => {
      const chip = element('span');
      const key = element('i', {style: `--series-color:${color}`, 'aria-hidden': 'true'});
      key.toggleAttribute('data-dashed', dashed);
      chip.append(key, name);
      legend.append(chip);
    };
    for (let value = minimum; value <= maximum + tick / 100; value += tick) {
      svg.append(line(left, y(value), right, y(value), {stroke: 'var(--line)'}),
        svgEl('text', {x: left - 8, y: y(value) + 4, 'text-anchor': 'end'}, number.format(value)));
    }
    if (reference && days.includes(reference.day)) {
      const at = x(days.indexOf(reference.day));
      svg.append(line(at, top, at, bottom, {stroke: 'var(--muted)', 'stroke-dasharray': '3 4'}),
        svgEl('text', {x: Math.max(87, Math.min(width - 87, at)), y: 15, 'text-anchor': 'middle'}, reference.label));
    }
    if (trend) {
      addLegend('线性拟合', 'var(--teal)', true);
      svg.append(line(left, y(trend[0]), right, y(trend[1]),
        {stroke: 'var(--teal)', 'stroke-width': 2, 'stroke-dasharray': '6 4', 'aria-hidden': 'true'}));
    }
    for (const [index, item] of series.entries()) {
      const dashed = index % 2 === 1;
      addLegend(item.name, item.color, dashed);
      let run = [], anchor;
      const flush = () => {
        if (run.length >= 2) svg.append(svgEl('polyline', {
          points: run.join(' '), fill: 'none', stroke: item.color, 'stroke-width': 2.4,
          'stroke-dasharray': dashed ? '4 4' : 'none', 'aria-hidden': 'true'
        }));
        run = [];
      };
      for (const [position, date] of days.entries()) {
        const value = item.data[date];
        if (!Number.isFinite(value)) flush();
        else {
          if (!run.length && anchor) run.push(anchor);
          run.push([x(position), y(value)]);
        }
        const previous = item.connectFrom?.[date];
        if (Number.isFinite(previous)) anchor = [x(position), y(previous)];
      }
      flush();
      const markerStep = Math.max(1, Math.ceil(days.length / 100));
      for (const [position, date] of days.entries()) {
        const value = item.data[date];
        if (!Number.isFinite(value)) continue;
        const note = pointNote?.(date);
        if (markerStep > 1 && position % markerStep !== 0 && !note && position !== days.length - 1
            && Number.isFinite(item.data[days[position - 1]]) && Number.isFinite(item.data[days[position + 1]])) continue;
        svg.append(svgEl('circle', {cx: x(position), cy: y(value), r: 3,
          fill: note ? 'var(--paper)' : item.color, stroke: item.color, 'aria-hidden': 'true'}));
      }
    }
    const tickCount = Math.min(days.length, Math.max(2, Math.floor((right - left) / 76)));
    for (let i = 0; i < tickCount; i++) {
      const index = Math.round(i * (days.length - 1) / Math.max(1, tickCount - 1));
      svg.append(svgEl('text', {x: x(index), y: 233, 'text-anchor': 'middle'}, days[index].slice(5).replace('-', '/')));
    }
    const spacing = (right - left) / Math.max(1, days.length - 1);
    for (const [index, date] of days.entries()) {
      if (!series.some(item => Number.isFinite(item.data[date]))) continue;
      const target = svgEl('rect', {x: x(index) - spacing / 2, y: top,
        width: spacing, height: bottom - top, fill: 'transparent'});
      const note = pointNote?.(date);
      const values = series.map(item => `${item.name}：${Number.isFinite(item.data[date]) ? num(item.data[date]) : '—'}`);
      interactive(target, [date + '（' + zone + '）', ...values, ...(note ? [note] : [])].join('\n'), readout);
      svg.append(target);
    }
    host.append(legend, svg);
  };

  const publicStarCounts = {...beijingStars};
  const originalForecast = window.drawStarForecast;
  window.drawStarForecast = function () {
    const result = originalForecast();
    const after = result.yesterday;
    const before = day(new Date(parse(after).getTime() - 86400000));
    const corrected = beijingStars[after] !== publicStarCounts[after] || beijingStars[before] !== publicStarCounts[before];
    const label = corrected ? '昨日核对净增' : '昨日采样净变化';
    const metric = $('star-forecast-status')?.lastElementChild?.querySelector('span');
    if (metric) metric.textContent = label + ' · ' + after;
    const note = $('star-forecast-note');
    if (corrected && note) note.textContent = note.textContent.replace(
      '昨日最终值以昨日最后一次采集为准。', '已核对昨日采样间跨午夜的加星时间。');
    return result;
  };
  window.setStarRosterBoundaryCounts = (counts, redraw = true) => {
    Object.assign(beijingStars, publicStarCounts);
    let corrected = 0;
    for (const [date, correction] of Object.entries(counts)) {
      const observed = D.history.stars_beijing?.[date];
      if (observed?.count === correction.sampleCount
          && Math.abs(Date.parse(observed.collected_at) / 1000 - correction.sampleTime) < 10) {
        beijingStars[date] = correction.settledCount;
        corrected++;
      }
    }
    const status = $('desktop-star-boundaries') || element('p', {id: 'desktop-star-boundaries', class: 'hint'});
    status.textContent = corrected
      ? '实测 Star 已按名单中可核实的加星时间修正跨午夜归属。留存预测沿用当时的数据。'
      : '实测 Star 来自每日末次公开采样。跨午夜的归属需完整名单核对。';
    $('star-forecast-note')?.after(status);
    if (redraw) {
      clearPin();
      drawStars();
      drawModels();
      drawProjectSummary();
    }
  };

  const original = $('popular-referrers');
  if (!original) return;
  const section = element('div', {id: 'desktop-referrals'});
  const selector = element('select', {'aria-label': '来源网站'});
  const range = element('select', {'aria-label': '来源趋势日期范围'});
  for (const [value, label] of [['14', '近 14 天'], ['30', '近 30 天'], ['90', '近 90 天'], ['all', '全部']]) {
    range.append(element('option', {value}, label));
  }
  range.value = '30';
  const snapshots = Object.entries(D.history.popular_traffic?.referrers || {})
    .filter(([time, rows]) => Number.isFinite(Date.parse(time)) && Array.isArray(rows))
    .sort(([a], [b]) => Date.parse(a) - Date.parse(b));
  const sources = [...new Set(snapshots.flatMap(([, rows]) => rows.map(row => row.referrer)))]
    .filter(Boolean).sort((a, b) => a.localeCompare(b, 'zh-CN'));
  const daily = new Map(snapshots.map(([time, rows]) => [beijingClock(time).slice(0, 10), rows]));
  for (const source of sources) selector.append(element('option', {value: source}, source));
  if (sources.includes('chnragdoll.github.io')) selector.value = 'chnragdoll.github.io';
  const controls = element('div', {class: 'controls'});
  const sourceLabel = element('label', {}, '来源网站 ');
  sourceLabel.append(selector);
  const rangeLabel = element('label', {}, '范围 ');
  rangeLabel.append(range);
  controls.append(sourceLabel, rangeLabel);
  section.append(controls,
    element('p', {class: 'muted'}, '北京时间每日最后一份来源快照 · 近 14 天滚动统计 · 未进入榜单的日期留空'),
    element('div', {id: 'desktop-referrer-chart'}),
    element('div', {id: 'desktop-referrer-readout', class: 'readout', 'aria-live': 'polite'})
  );
  original.before(section);
  const details = element('details');
  details.append(element('summary', {}, '查看来源与热门内容快照'));
  section.after(details);
  details.append(original, $('popular-paths'));

  const downloadSelector = $('download-change-view');
  if (downloadSelector?.querySelector('option[value="daily"]')) downloadSelector.value = 'daily';

  function refreshReferrals() {
    if (!section.getClientRects().length) return;
    const first = daily.keys().next().value, last = [...daily.keys()].at(-1);
    const start = first && range.value !== 'all'
      ? [first, day(new Date(parse(last).getTime() - (Number(range.value) - 1) * 86400000))].sort().at(-1)
      : first;
    const days = start ? dates(start, last) : [];
    const counts = {}, uniques = {};
    for (const date of days) {
      const row = daily.get(date)?.find(item => item.referrer === selector.value);
      if (row) {
        counts[date] = row.count;
        uniques[date] = row.uniques;
      }
    }
    $('desktop-referrer-readout').textContent = '';
    drawChart('desktop-referrer-chart', days,
      [{name: '浏览次数（PV）', data: counts, color: 'var(--blue)'},
        {name: '独立访客（UV）', data: uniques, color: 'var(--teal)'}],
      'desktop-referrer-readout', null, '北京时间', undefined,
      {day: '2026-11-20', label: '11/20 GSC 曝光归零'});
  }
  for (const control of [selector, range]) control.addEventListener('change', () => {
    clearPin();
    refreshReferrals();
  });
  new ResizeObserver(refreshReferrals).observe(section);
  window.refreshStarRosterCharts = refreshReferrals;
})();
