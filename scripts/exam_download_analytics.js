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
  let onPreferenceChange=()=>{};
  let channelStorageFailed=false;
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

    onPreferenceChange();
    preference.checked = next === "full";
    preference.disabled = protect;
    if (limitedButton) limitedButton.disabled = protect || (choice === "limited" && next === "limited");
    if (rejectButton) rejectButton.disabled = protect || choice === "no";
    if (rejectTop) rejectTop.disabled = protect;
    if (notice) notice.hidden = !(next === "limited" && choice === null);
    if (stateLabel && !hasGA) stateLabel.textContent = "";
    else if (stateLabel) stateLabel.textContent = protect ? "当前：已遵循浏览器隐私信号，关闭 GA4" :
      next === "full" ? "当前：已同意 Cookie 统计" :
      next === "limited" ? "当前：无 Cookie 有限统计" :
      "当前：GA4 已关闭";
  }

  function saveChoice(value, broad=false) {
    // The existing generic refusal stays broad. New GA-only changes do not change
    // the independent download preference, and cannot undo a legacy refusal.
    if(script.dataset.sourceTracking==="1" && (broad || !channelChoice)) {
      const keep=broad||choice==="no"?"no":"yes";
      try {localStorage.setItem(channelKey,keep);} catch {channelStorageFailed=true;}
    }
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
  rejectTop?.addEventListener("click", () => saveChoice("no",true));

  window.addEventListener("storage", event => {
    if (event.key !== key && event.key !== null) {onPreferenceChange();return;}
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

  // The server counts the actual tagged GET, not a separate beacon. Keep original
  // hrefs in static HTML: no JS, blocked localStorage and private browsing choices
  // can always download directly, and static mirrors never mislabel a channel.
  const releasePrefix="https://github.com/CHNragdoll/anki-pipeline/releases/download/";
  const gateway="https://kaoyan.dad.ac.cn/api/download-source/";
  const channelKey=site+"-anonymous-download-channel";
  const channelOpt=document.getElementById("download-source-allowed");
  const channelState=document.getElementById("download-source-state");
  let channelChoice=null;
  function reloadChannelChoice() {
    try {channelChoice=localStorage.getItem(channelKey);}
    catch {channelChoice="no";channelStorageFailed=true;}
  }
  function channel() {
    if (script.dataset.sourceTracking!=="1" || privacySignal() || !storageReadable || channelStorageFailed ||
        (channelChoice!==null&&channelChoice!=="yes") || (channelChoice===null&&choice==="no") ||
        window.top !== window.self) return "";
    if(location.origin==="https://kaoyan.dad.ac.cn") return "website";
    if(location.origin==="https://chnragdoll.github.io" && location.pathname.startsWith("/anki-pipeline/")) return "legacy";
    return "";
  }
  function retag(link) {
    const direct=link.dataset.channelOriginal || link.href;
    if(!direct?.startsWith(releasePrefix) || link.dataset.channelBypass!==undefined ||
       !/^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\/[A-Za-z0-9][A-Za-z0-9._+-]{0,200}\.(?:pdf|zip|apkg|txt)$/i.test(direct.slice(releasePrefix.length))) return;
    const c=channel();
    let pagePath=c==="legacy"?location.pathname.slice("/anki-pipeline".length):location.pathname;
    pagePath=pagePath.replace(/\/index\.html$/,"/");
    const safe=/^\/(?:$|(?:math|politics|english|cs408|management199|economics396|answer-sheets|workbooks)\/$|(?:catalog|resources)\/[A-Za-z0-9][A-Za-z0-9._-]{0,120}\/$)/.test(pagePath);
    const target=c?gateway+c+"?asset="+encodeURIComponent(direct)+(safe?"&page="+encodeURIComponent(pagePath):""):direct;
    if(link.href!==target){link.dataset.channelOriginal=direct;link.href=target;}
  }
  function refreshLinks() {
    if(script.dataset.sourceTracking!=="1") return;
    const active=Boolean(channel());
    document.querySelectorAll?.("a[href]").forEach(retag);
    if(channelOpt) {channelOpt.checked=active;channelOpt.disabled=privacySignal() || !storageReadable || channelStorageFailed;}
    if(channelState) channelState.textContent=channelStorageFailed?"当前：偏好不可保存，本页使用不计数直链":active?"当前：按下载入口计数":"当前：使用原始直链，不计入口";
  }
  onPreferenceChange=()=>{reloadChannelChoice();refreshLinks();};
  onPreferenceChange();
  channelOpt?.addEventListener("change",()=>{
    if(!privacySignal()) {
      channelChoice=channelOpt.checked?"yes":"no";
      try {localStorage.setItem(channelKey,channelChoice);} catch {channelChoice="no";channelStorageFailed=true;}
    }
    refreshLinks();
  });
  // New cards are rendered dynamically. Change links, never cancel/reissue a navigation.
  if(script.dataset.sourceTracking==="1" && typeof MutationObserver!=="undefined"){
    new MutationObserver(records=>{
      for(const r of records){
        if(r.type==="attributes" && r.target.matches?.("a[href]")) {
          if(r.target.dataset.channelOriginal && !r.target.href.startsWith(gateway) &&
             r.target.href!==r.target.dataset.channelOriginal) delete r.target.dataset.channelOriginal;
          retag(r.target);
        }
        for(const n of r.addedNodes||[]) {
          if(n.matches?.("a[href]")) retag(n);
          n.querySelectorAll?.("a[href]").forEach(retag);
        }
      }
    }).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:["href"]});
  }
  for(const type of ["click","auxclick","contextmenu","pointerdown","focusin"])
    document.addEventListener(type,event=>{
      const link=event.target.closest?.("a[href]");
      if(link) retag(link);
    },true);

  function recordDownload(event) {
    if (privacySignal() && currentMode !== "off") refreshMode();
    if (currentMode === "off" || event.defaultPrevented ||
        (event.type === "auxclick" && event.button !== 1)) return;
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
