// Serve the Pages project at the domain root without changing GitHub's Pages domain.
const origin = "https://chnragdoll.github.io";
const prefix = "/anki-pipeline/";

export default {
  async fetch(request) {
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
    const headers = new Headers();
    for (const name of ["Range", "If-None-Match", "If-Modified-Since"]) {
      if (request.headers.has(name)) headers.set(name, request.headers.get(name));
    }
    const response = await fetch(upstream, {method: request.method, headers, redirect: "manual"});
    const target = response.headers.get("Location");
    if (!target) return response;
    const redirect = new URL(target, upstream);
    if (redirect.origin !== origin || !redirect.pathname.startsWith(prefix)) return response;
    url.pathname = redirect.pathname.slice(prefix.length - 1);
    url.search = redirect.search;
    url.hash = redirect.hash;
    return Response.redirect(url.href, response.status);
  }
};
