import {downloadSourceRoute} from "./download-sources.mjs";
import {interactionRoute} from "./interactions.mjs";
// Serve the Pages project at the domain root without changing GitHub's Pages domain.
const origin = "https://chnragdoll.github.io";
const prefix = "/anki-pipeline/";

// This is an operator-reviewed allowlist, not a jurisdictional legal determination.
// Always leave visitors in these regions and unknown locations opt-in.
const optInOnly = new Set([
  "AT", "BE", "BG", "CH", "CN", "CY", "CZ", "DE", "DK", "EE", "ES", "FI",
  "FR", "GB", "GR", "HR", "HU", "IE", "IS", "IT", "LI", "LT", "LU",
  "LV", "MT", "NL", "NO", "PL", "PT", "RO", "SE", "SI", "SK",
]);
export function hasPrivacySignal(request) {
  return request.headers.get("Sec-GPC") === "1" || request.headers.get("DNT") === "1";
}
export function limitedAnalyticsAllowed(request, approvedRegions = "") {
  if (hasPrivacySignal(request)) return false;
  const country = request.cf?.country?.toUpperCase();
  const region = request.cf?.regionCode?.toUpperCase();
  if (!country || !/^[A-Z]{2}$/.test(country) || country === "XX" || optInOnly.has(country))
    return false;
  const approved = new Set(approvedRegions.toUpperCase().split(/[\s,]+/).filter(Boolean));
  // US privacy requirements can vary by state. Require a specific reviewed state.
  if (country === "US") return Boolean(region && approved.has(country + "-" + region));
  return approved.has(country) || Boolean(region && approved.has(country + "-" + region));
}
function htmlRoute(request, url) {
  const name = url.pathname.split("/").pop();
  return !name || !name.includes(".") || /\.html?$/i.test(name) ||
    (request.headers.get("Accept") || "").includes("text/html");
}

export default {
  async fetch(request, env, ctx) {
    const attribution=await downloadSourceRoute(request,env,ctx);
    if (attribution) return attribution;
    const interaction=await interactionRoute(request,env,ctx);
    if (interaction) return interaction;
    if (!["HEAD", "GET"].includes(request.method))
      return new Response(null, {status: 405, headers: {Allow: "GET, HEAD"}});
    const url = new URL(request.url);
    // Both hosts publish the same canonical URLs in the XML sitemap.
    if (url.pathname === "/robots.txt") {
      return new Response(request.method === "HEAD" ? null :
        "Sitemap: https://kaoyan.dad.ac.cn/sitemap.xml\n", {
        headers: {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "public, max-age=600"}
      });
    }
    const upstream = new URL(origin);
    upstream.pathname = prefix + url.pathname.slice(1);
    upstream.search = url.search;
    const approved = env?.GA4_LIMITED_REGIONS || "";
    const privacy = hasPrivacySignal(request);
    // A region-dependent HTML response cannot be revalidated against a shared
    // origin ETag or cached across visitors. The upstream, unmodified page may
    // still benefit from its ordinary CDN cache.
    const mayRewrite = Boolean(approved.trim() || privacy);
    const headers = new Headers();
    for (const name of ["Range", "If-None-Match", "If-Modified-Since"]) {
      if (request.headers.has(name) && !(mayRewrite && htmlRoute(request, url)))
        headers.set(name, request.headers.get(name));
    }
    const response = await fetch(upstream, {method: request.method, headers, redirect: "manual"});
    const target = response.headers.get("Location");
    if (target) {
      const redirect = new URL(target, upstream);
      if (redirect.origin !== origin || !redirect.pathname.startsWith(prefix)) return response;
      url.pathname = redirect.pathname.slice(prefix.length - 1);
      url.search = redirect.search;
      url.hash = redirect.hash;
      return Response.redirect(url.href, response.status);
    }
    if (!mayRewrite || response.status !== 200 ||
        !(response.headers.get("Content-Type") || "").toLowerCase().startsWith("text/html"))
      return response;
    const resultHeaders = new Headers(response.headers);
    resultHeaders.set("Cache-Control", "private, no-store");
    for (const name of ["ETag", "Last-Modified", "Content-Length", "Content-MD5", "Accept-Ranges"])
      resultHeaders.delete(name);
    if (request.method === "HEAD")
      return new Response(null, {status: response.status, headers: resultHeaders});
    const allow = limitedAnalyticsAllowed(request, approved);
    const personalized = new Response(response.body, {status: response.status, headers: resultHeaders});
    return new HTMLRewriter().on('script[data-measurement-id]', {
      element(element) {
        if (!(element.getAttribute("src") || "").includes("download-analytics.js")) return;
        element.removeAttribute("data-limited-analytics");
        element.removeAttribute("data-analytics-privacy-block");
        if (allow) element.setAttribute("data-limited-analytics", "allowed");
        if (privacy) element.setAttribute("data-analytics-privacy-block", "true");
      }
    }).transform(personalized);
  }
};
