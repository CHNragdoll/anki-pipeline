(() => {
  const measurementId = document.currentScript?.dataset.measurementId;
  const preference = document.getElementById("download-analytics-enabled");
  if (!/^G-[A-Z0-9]+$/.test(measurementId ?? "") || !preference) return;

  const site = document.currentScript.dataset.site || "anki-pipeline";
  const key = site + "-analytics-v2";
  const page = {page_location: location.origin + location.pathname,
    page_referrer: document.referrer ? new URL(document.referrer).origin : "",
    send_to: measurementId};
  let converted = false;
  const disableFlag = "ga-disable-" + measurementId;
  let tagLoaded = false;

  function gtag() { window.dataLayer.push(arguments); }

  function allowAnalytics(allowed) {
    window[disableFlag] = !allowed;
    if (!allowed || tagLoaded) return;
    tagLoaded = true;
    window.dataLayer = window.dataLayer || [];
    gtag("js", new Date());
    gtag("config", measurementId, {
      ...page, send_page_view: false,
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
    });
    gtag("event", "site_page_view", page);
    const tag = document.createElement("script");
    tag.async = true;
    tag.src = "https://www.googletagmanager.com/gtag/js?id=" + measurementId;
    document.head.append(tag);
  }

  try { preference.checked = localStorage.getItem(key) === "yes"; } catch {}
  allowAnalytics(preference.checked);
  preference.addEventListener("change", () => {
    try { localStorage.setItem(key, preference.checked ? "yes" : "no"); } catch {}
    allowAnalytics(preference.checked);
  });

  window.addEventListener("storage", event => {
    if (event.key !== key && event.key !== null) return;
    preference.checked = event.newValue === "yes";
    allowAnalytics(preference.checked);
  });

  function recordDownload(event) {
    if (!preference.checked || event.defaultPrevented || (event.type === "auxclick" && event.button !== 1)) return;
    const link = event.target.closest?.("a[data-download-slot], a[href^='https://github.com/CHNragdoll/yanxishi/releases/download/']");
    if (!link) return;
    if (!converted) {
      converted = true;
      gtag("event", "site_download_page", page);
    }
    gtag("event", "release_download_click", {
      download_slot: link.dataset.downloadSlot || "yanxishi." + link.pathname.split("/").pop(),
      ...page,
    });
  }

  document.addEventListener("click", recordDownload);
  document.addEventListener("auxclick", recordDownload);
})();
