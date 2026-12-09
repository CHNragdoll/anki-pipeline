const deadline = Date.parse("2026-12-19T08:30:00+08:00");
const opening = "北京时间 2026 年 12 月 19 日 08:30";
const started = "2027 考研初试已开考";
const countdown = "2027 考研初试倒计时";

function tile(index, label, interval, frames, left) {
  const x = 390 + index * 128;
  const cycle = frames * interval;
  const whole = Math.ceil(left);
  const elapsed = cycle - 1 - (whole % cycle) + (whole - left);
  const positions = Array.from({ length: frames }, (_, row) => `0 ${-40 * row}`).join(";");
  const rows = Array.from({ length: frames }, (_, row) => {
    const value = String(frames - row - 1).padStart(2, "0");
    return `<text x="${x + 60}" y="${71 + 40 * row}" text-anchor="middle"><tspan class="number">${value}</tspan><tspan class="muted" dx="6" font-size="14">${label}</tspan></text>`;
  }).join("");
  return `<rect class="tile" x="${x}" y="24" width="120" height="76" rx="9"/>
    <svg x="${x}" y="42" width="120" height="40" viewBox="${x} 42 120 40"><g>
    <animateTransform attributeName="transform" type="translate" calcMode="discrete" values="${positions}" begin="${-elapsed}s" dur="${cycle}s" repeatCount="indefinite"/>
    ${rows}</g></svg>`;
}

export function render(now) {
  const left = Math.max(0, (deadline - now) / 1000);
  const whole = Math.ceil(left);
  const days = Math.floor(whole / 86400);
  const title = left ? countdown : started;
  const remaining = left ? `${days} 天 ${Math.floor(whole / 3600) % 24} 小时 ${Math.floor(whole / 60) % 60} 分 ${whole % 60} 秒` : "已开考";
  const tiles = left ? [
    ["天", 86400, days + 1], ["小时", 3600, 24], ["分", 60, 60], ["秒", 1, 60]
  ].map(([label, interval, frames], index) => tile(index, label, interval, frames, left)).join("") : "";
  const finish = left ? `<g visibility="hidden">
    <set attributeName="visibility" to="visible" begin="${left}s" fill="freeze"/>
    <rect class="panel-fill" x="39" y="24" width="855" height="77"/>
    <text class="label" x="42" y="56">${started}</text>
    <text class="muted" x="42" y="81" font-size="14">${opening}</text>
  </g>` : "";
  return `<svg xmlns="http://www.w3.org/2000/svg" width="924" height="124" viewBox="0 0 924 124" role="img" aria-labelledby="title desc">
  <title id="title">${title}</title>
  <desc id="desc">${opening}，${remaining}</desc>
  <metadata>${new Date(now).toISOString()}</metadata>
  <style>
    .panel { fill: #f6f8fa; stroke: #d0d7de; }
    .panel-fill { fill: #f6f8fa; }
    .tile { fill: #fff; stroke: #d0d7de; }
    .label { fill: #1f2328; font-size: 24px; font-weight: 700; }
    .muted { fill: #59636e; }
    .accent, .number { fill: #0969da; }
    .number { font: 700 28px SFMono-Regular, Consolas, monospace; }
    @media (prefers-color-scheme: dark) {
      .panel { fill: #151b23; stroke: #3d444d; }
      .panel-fill { fill: #151b23; }
      .tile { fill: #0d1117; stroke: #3d444d; }
      .label { fill: #e6edf3; }
      .muted { fill: #9198a1; }
      .accent, .number { fill: #58a6ff; }
    }
  </style>
  <rect class="panel" x=".5" y=".5" width="923" height="123" rx="14"/>
  <rect class="accent" x="24" y="31" width="4" height="61" rx="2"/>
  <g font-family="system-ui, -apple-system, PingFang SC, Microsoft YaHei, sans-serif">
    <text class="label" x="42" y="56">${title}</text>
    <text class="muted" x="42" y="81" font-size="14">${opening}</text>
    ${tiles}
    ${finish}
  </g>
</svg>`;
}

export default {
  fetch(request) {
    if (new URL(request.url).pathname !== "/countdown.svg") {
      return new Response("Not found", { status: 404 });
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    return new Response(request.method === "HEAD" ? null : render(Date.now()), {
      headers: {
        "Content-Type": "image/svg+xml; charset=utf-8",
        "Cache-Control": "no-store, no-cache, max-age=0, must-revalidate",
      },
    });
  },
};
