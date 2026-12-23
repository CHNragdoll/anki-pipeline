(() => {
  const hour = 3600000;
  const dayLength = 24 * hour;
  const beijingDay = time => new Date(time + 8 * hour).toISOString().slice(0, 10);
  const clockHour = time => ((time + 8 * hour) % dayLength) / hour;
  const previousDay = date => beijingDay(Date.parse(date) - dayLength);
  const average = values => values.reduce((sum, value) => sum + value, 0) / values.length;
  const quantile = (sorted, fraction) => {
    const index = (sorted.length - 1) * fraction;
    const lower = Math.floor(index);
    return sorted[lower] + (sorted[Math.ceil(index)] - sorted[lower]) * (index - lower);
  };
  const range = values => {
    const sorted = values.slice().sort((left, right) => left - right);
    return [quantile(sorted, 0.1), quantile(sorted, 0.9)];
  };

  function downloadTimeline(samples, assets, slotIDs) {
    const ids = new Set(slotIDs ?? Object.keys(assets).filter(id => /\.(pdf|apkg)$/i.test(assets[id]?.[1] ?? '')));
    const result = [];
    let previous = new Map(), count = 0;
    const ordered = Object.entries(samples).map(([time, row]) => [Date.parse(time), row])
      .filter(([time, row]) => Number.isFinite(time) && Number.isFinite(row.total)
        && Object.keys(row.counts || {}).length > 0).sort(([left], [right]) => left - right);
    for (const [time, row] of ordered) {
      const current = new Map();
      for (const [id, value] of Object.entries(row.counts)) {
        if (!ids.has(id) || !Number.isFinite(value) || value < 0) continue;
        const last = previous.get(id) ?? value;
        current.set(id, Math.max(last, value));
        count += Math.max(0, value - last);
      }
      // An absent attachment supplies no count. Its first observation establishes a baseline.
      if (current.size) result.push({time, count});
      previous = current;
    }
    return result;
  }

  function summarize(samples, today) {
    const groups = new Map();
    for (const sample of samples) {
      if (!Number.isFinite(sample.time) || !Number.isFinite(sample.count)) continue;
      const date = beijingDay(sample.time);
      if (date > today) continue;
      if (!groups.has(date)) groups.set(date, []);
      groups.get(date).push(sample);
    }
    const latest = new Map();
    for (const [date, rows] of groups) {
      rows.sort((left, right) => left.time - right.time);
      latest.set(date, rows.at(-1));
    }
    const usableClose = date => {
      const sample = latest.get(date);
      return sample && clockHour(sample.time) >= 21 ? sample : undefined;
    };
    const closed = [];
    const current = latest.get(today);
    const baseline = usableClose(previousDay(today));
    const tails = [];
    for (const date of [...groups.keys()].sort()) {
      if (date === today) continue;
      const close = usableClose(date);
      const start = usableClose(previousDay(date));
      if (!close || !start) continue;
      closed.push({date, change: close.count - start.count});
      if (!current) continue;
      const cutoff = clockHour(current.time);
      // Compare only samples close to the same Beijing clock time, before that day's closing sample.
      const match = groups.get(date).filter(row => row.time < close.time && Math.abs(clockHour(row.time) - cutoff) <= 0.75)
        .sort((left, right) => Math.abs(clockHour(left.time) - cutoff) - Math.abs(clockHour(right.time) - cutoff))[0];
      if (match) tails.push(close.count - match.count);
    }
    return {current, observed: current && baseline ? current.count - baseline.count : null, tails: tails.slice(-21), closed};
  }

  function nowcast(summary) {
    const {observed, tails} = summary;
    if (observed === null || tails.length < 5) return null;
    return {point: observed + average(tails), band: range(tails).map(value => observed + value), days: tails.length};
  }

  function nextWeek(closed, latestExpected) {
    const weeks = [];
    let recent = null;
    for (let i = 6; i < closed.length; i++) {
      const days = closed.slice(i - 6, i + 1);
      if (days.some(({date}, index) => index && previousDay(date) !== days[index - 1].date)) continue;
      const value = days.reduce((sum, row) => sum + row.change, 0);
      weeks.push(value);
      if (days[6].date === latestExpected) recent = value;
    }
    if (recent === null) return null;
    return {point: recent, band: weeks.length >= 5 ? range(weeks) : null, weeks: weeks.length};
  }

  const model = {beijingDay, previousDay, downloadTimeline, summarize, nowcast, nextWeek};
  if (typeof module === 'object' && module.exports) module.exports = model;
  else window.StarRosterForecast = model;
})();
