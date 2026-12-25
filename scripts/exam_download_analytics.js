(() => {
  const script = document.currentScript;
  const measurementId = script?.dataset.measurementId;
  const preference = document.getElementById("download-analytics-enabled");
  const hasGA = /^G-[A-Z0-9]+$/.test(measurementId ?? "");
  if ((!hasGA && script?.dataset.sourceTracking !== "1") || !preference) return;

  // Migrate existing yes/no choices without ever changing their meaning.
  const site = script.dataset.site || "anki-pipeline";
  const key = site + "-analytics-v2";
  const limitedButton = document.getElementById("download-analytics-limited");
  const rejectButton = document.getElementById("download-analytics-reject");
  const rejectTop = document.getElementById("download-analytics-reject-top");
  const stateLabel = document.getElementById("download-analytics-state");
  const notice = document.getElementById("download-analytics-notice");
  let allowedByEdge = hasGA && script.dataset.limitedAnalytics === "allowed";
  const blockedByEdge = script.dataset.analyticsPrivacyBlock === "true";
  const page = {page_location: location.origin + location.pathname,
    page_referrer: document.referrer ? new URL(document.referrer).origin : "",
    send_to: measurementId};
  let converted = false;
  let pageViewSent = false;
  const disableFlag = "ga-disable-" + measurementId;
  let tagLoaded = false;
  let currentMode = "off";
  let choice = null;
  let storageReadable = true;

  function privacySignal() {
    return blockedByEdge || navigator.globalPrivacyControl === true ||
      navigator.doNotTrack === "1" || window.doNotTrack === "1";
  }
  function consent(analytics) {
    return {analytics_storage: analytics, ad_storage: "denied",
      ad_user_data: "denied", ad_personalization: "denied"};
  }
  function gtag() { window.dataLayer.push(arguments); }

  function startTag(mode) {
    const storage = mode === "full" ? "granted" : "denied";
    window[disableFlag] = false;
    if (!tagLoaded) {
      tagLoaded = true;
      window.dataLayer = window.dataLayer || [];
      // Consent defaults MUST precede the GA tag configuration and events.
      gtag("consent", "default", consent("denied"));
      if (storage === "granted") gtag("consent", "update", consent("granted"));
      gtag("set", "ads_data_redaction", true);
      gtag("set", "url_passthrough", false);
      gtag("js", new Date());
      gtag("config", measurementId, {
        ...page, send_page_view: false,
        allow_google_signals: false,
        allow_ad_personalization_signals: false,
      });
      const tag = document.createElement("script");
      tag.async = true;
      tag.referrerPolicy = "no-referrer";
      tag.src = "https://www.googletagmanager.com/gtag/js?id=" + measurementId;
      document.head.append(tag);
    } else if (currentMode !== mode) {
      gtag("consent", "update", consent(storage));
    }
    if (!pageViewSent) {
      pageViewSent = true;
      gtag("event", "site_page_view", page);
    }
  }

  function refreshMode() {
    const protect = privacySignal();
    let next = "off";
    if (!protect) {
      if (choice === "yes") next = "full";
      else if (choice === "limited") next = "limited";
      else if (choice === null && storageReadable && allowedByEdge) next = "limited";
    }

    if (next === "off") {
      // Google's documented opt-out flag disables both cookies and transmissions.
      // Set it before the denied update; explicit refusal never falls back to pings.
      window[disableFlag] = true;
      if (tagLoaded && currentMode !== "off")
        gtag("consent", "update", consent("denied"));
    } else {
      if (hasGA) startTag(next);
    }
    currentMode = next;

    preference.checked = next === "full";
    preference.disabled = protect;
    if (limitedButton) limitedButton.disabled = protect || (choice === "limited" && next === "limited");
    if (rejectButton) rejectButton.disabled = protect || choice === "no";
    if (rejectTop) rejectTop.disabled = protect;
    if (notice) notice.hidden = !(next === "limited" && choice === null);
    if (stateLabel && !hasGA) stateLabel.textContent = protect ? "当前：已遵循浏览器隐私信号，关闭来源统计" :
      next === "off" ? "当前：来源统计已关闭" : "当前：匿名来源统计已开启";
    else if (stateLabel) stateLabel.textContent = protect ? "当前：已遵循浏览器隐私信号，关闭 GA4" :
      next === "full" ? "当前：已同意 Cookie 统计" :
      next === "limited" ? "当前：无 Cookie 有限统计" :
      "当前：GA4 已关闭";
  }

  function saveChoice(value) {
    choice = value;
    try { localStorage.setItem(key, value); } catch {}
    refreshMode();
  }

  try {
    const stored = localStorage.getItem(key);
    choice = stored === null || ["yes", "no", "limited"].includes(stored) ? stored : "no";
  } catch { storageReadable = false; }
  refreshMode();

  preference.addEventListener("change", () => {
    if (!privacySignal()) saveChoice(preference.checked ? "yes" : "no");
    else refreshMode();
  });
  limitedButton?.addEventListener("click", () => {
    if (!privacySignal()) saveChoice("limited");
    else refreshMode();
  });
  rejectButton?.addEventListener("click", () => saveChoice("no"));
  rejectTop?.addEventListener("click", () => saveChoice("no"));

  window.addEventListener("storage", event => {
    if (event.key !== key && event.key !== null) return;
    // Clearing preferences in another tab fails closed on the current page.
    choice = ["yes", "no", "limited"].includes(event.newValue) ? event.newValue : "no";
    refreshMode();
  });
  window.addEventListener("pageshow", event => {
    // Restore from bfcache with the current preference and privacy signal.
    // Do not reuse geographic eligibility from an old document on restoration.
    if (event.persisted) allowedByEdge = false;
    try {
      const stored = localStorage.getItem(key);
      if (stored !== choice) choice = ["yes", "no", "limited"].includes(stored) ? stored : "no";
    } catch {}
    refreshMode();
  });

  let recentHref = "", recentAt = 0;
  function sourceClick(event) {
    if (script.dataset.sourceTracking !== "1" || event.isTrusted !== true) return;
    const legacy = location.origin === "https://chnragdoll.github.io" && location.pathname.startsWith("/anki-pipeline/");
    if (!legacy && location.origin !== "https://kaoyan.dad.ac.cn") return;
    const href = event.target.closest?.("a[href]")?.href;
    if (!href?.startsWith("https://github.com/CHNragdoll/anki-pipeline/releases/download/")) return;
    const now = Date.now();
    if (recentHref === href && now - recentAt < 750) return;
    recentHref = href; recentAt = now;
    // Direct href and native browser navigation remain intact, including when no request gets through.
    try {
      void fetch("https://kaoyan.dad.ac.cn/api/download-source/click?asset=" + encodeURIComponent(href),
        {method:"POST",mode:"cors",credentials:"omit",referrerPolicy:"no-referrer",keepalive:true}).catch(()=>{});
    } catch {}
  }

  function recordDownload(event) {
    if (privacySignal() && currentMode !== "off") refreshMode();
    if (currentMode === "off" || event.defaultPrevented ||
        (event.type === "auxclick" && event.button !== 1)) return;
    sourceClick(event);
    if (!hasGA) return;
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
