
// Refresh every time Anki reuses its card webview; bind delegated events once.
(function () {
  var key = 'anki:exam-source-reader:v1';
  var pronunciationKey = 'anki-dictionary-pronunciation-v1';
  function isPronunciation(source) {
    return source === 'oxford' || source === 'webster';
  }
  function pronunciationName(source) {
    return source === 'webster' ? '韦氏' : '牛津';
  }
  function preferredPronunciation(fallback) {
    // Keep an in-memory choice when a webview can read storage but cannot write
    // it. Same-origin changes refresh this value through the storage event.
    var source = window.__ankiDictionaryPronunciation;
    if (!isPronunciation(source)) {
      try { source = localStorage.getItem(pronunciationKey); } catch (_) {}
    }
    if (!isPronunciation(source)) source = isPronunciation(fallback) ? fallback : 'oxford';
    window.__ankiDictionaryPronunciation = source;
    return source;
  }
  function dictionaryRecording(block, source) {
    var found = null;
    block.querySelectorAll('audio').forEach(function (audio) {
      if (!found && audio.dataset.dictionarySource === source && audio.getAttribute('src')) found = audio;
    });
    if (found) return found;
    // A missing source may use another packaged recording only when the build
    // explicitly declares that per-word exception. Never follow a fallback
    // chain or infer that the first audio element has the requested identity.
    var fallback = block.getAttribute('data-fallback-' + source);
    if (!isPronunciation(fallback) || fallback === source) return null;
    block.querySelectorAll('audio').forEach(function (audio) {
      if (!found && audio.dataset.dictionarySource === fallback && audio.getAttribute('src')) found = audio;
    });
    return found;
  }
  function pronunciationException(source, audio) {
    var actual = audio && audio.dataset.dictionarySource;
    return isPronunciation(actual) && actual !== source ? pronunciationName(source) + '未收录，此词使用' + pronunciationName(actual) + '录音' : '';
  }
  function refreshPronunciation() {
    document.querySelectorAll('.dictionary-word-audio').forEach(function (block) {
      var source = preferredPronunciation(block.dataset.defaultSource);
      var card = block.closest('.vocab-front');
      var heading = card && card.querySelector('.card-heading');
      var setting = block.querySelector('.dictionary-audio-setting') || heading && heading.querySelector('.dictionary-audio-setting');
      // Keep the source setting in the same top row as metadata, independently
      // of the centered word, IPA and replay button. Repeated Anki refreshes
      // reuse the moved label instead of cloning controls or losing its value.
      if (setting && heading && setting.parentElement !== heading) {
        heading.insertBefore(setting, heading.querySelector('.card-meta'));
      }
      var control = setting ? setting.querySelector('.dictionary-audio-source') : block.querySelector('.dictionary-audio-source');
      var button = block.querySelector('.preview-word-play');
      var status = block.querySelector('.word-audio-status');
      var audio = dictionaryRecording(block, source);
      var available = !!audio;
      var exception = pronunciationException(source, audio);
      var actual = audio ? audio.dataset.dictionarySource : source;
      var replayLabel = '播放' + pronunciationName(actual) + '单词发音' + (exception ? '（' + pronunciationName(source) + '未收录）' : '');
      if (control) control.value = source;
      if (button) {
        button.disabled = !available;
        button.setAttribute('aria-disabled', String(!available));
        button.setAttribute('aria-label', replayLabel);
        button.title = available ? replayLabel : pronunciationName(source) + '发音暂无收录';
      }
      if (status) status.textContent = available ? exception : pronunciationName(source) + '发音暂无收录';
    });
  }
  function refreshDefinitions() {
    document.querySelectorAll('.primary-definition').forEach(function (section) {
      var definition = section.querySelector('.dictionary-definition');
      var enriched = !!definition;
      var fromWordbook = definition && definition.getAttribute('data-dictionary') === 'wordbook';
      var fromEcdict = definition && definition.getAttribute('data-dictionary') === 'ecdict';
      var title = section.querySelector('.field-title');
      var meanings = section.closest('.meaning-section');
      var secondary = meanings && meanings.querySelector('.secondary-definition');
      if (enriched) section.setAttribute('data-dictionary-definition', 'oxford');
      else section.removeAttribute('data-dictionary-definition');
      if (title) title.textContent = fromEcdict ? 'ECDICT 释义（牛津未收录）' : fromWordbook ? '词表释义（牛津未收录）' : enriched ? '牛津释义' : '核心释义';
      if (enriched) section.setAttribute('data-definition-source', fromEcdict ? 'ecdict' : fromWordbook ? 'wordbook' : 'oxford');
      else section.removeAttribute('data-definition-source');
      if (secondary) secondary.hidden = enriched;
    });
  }
  function refreshForms() {
    document.querySelectorAll('.forms-section').forEach(function (section) {
      var heading = section.querySelector('.field-title');
      // Dictionary forms already supply separate titles for inflections and
      // word-family members. Keep the legacy heading only for ungrouped cards.
      if (heading) heading.hidden = !!section.querySelector('.dictionary-form-groups');
    });
  }
  function firstLine(card) {
    var word = card && card.querySelector('.word');
    if (!word) return '';
    var copy = word.cloneNode(true);
    copy.querySelectorAll('br').forEach(function (br) { br.replaceWith('\n'); });
    return (copy.textContent || '').split(/\r?\n/)[0].trim();
  }
  function isReader(reader) {
    return reader === 'latex' || reader === 'full-paper';
  }
  function preferredReader(fallback) {
    var reader = window.__ankiExamSourceReader;
    if (!isReader(reader)) {
      try { reader = localStorage.getItem(key); } catch (_) {}
    }
    if (!isReader(reader)) reader = isReader(fallback) ? fallback : 'latex';
    window.__ankiExamSourceReader = reader;
    return reader;
  }
  function sourceUrl(value) {
    if (typeof value !== 'string' || /[\u0000-\u0020\u007f]/.test(value)) return '';
    try {
      var url = new URL(value);
      if ((url.protocol === 'http:' || url.protocol === 'https:') && url.hostname && !url.username && !url.password) return value;
    } catch (_) {}
    return '';
  }
  function updateJump(link, reader) {
    var url = sourceUrl(reader === 'latex' ? link.dataset.latexUrl : link.dataset.fullPaperUrl);
    if (url) {
      link.href = url;
      link.removeAttribute('aria-disabled');
    } else {
      link.removeAttribute('href');
      link.setAttribute('aria-disabled', 'true');
    }
    link.title = '在' + (reader === 'latex' ? ' LaTeX 重排版' : '整卷版') + '定位原句';
  }
  function stopPreviewWord(message) {
    var state = window.__ankiPreviewWordPlayback;
    if (!state) return;
    window.__ankiPreviewWordPlayback = null;
    state.audio.onended = null;
    state.audio.onerror = null;
    state.audio.pause();
    try { state.audio.currentTime = 0; } catch (_) {}
    state.button.setAttribute('aria-pressed', 'false');
    if (state.status) state.status.textContent = message || state.restingMessage || '';
  }
  function playPreviewWord(button) {
    var dictionary = button.closest('.dictionary-word-audio');
    var recording = dictionary || button.closest('.recorded-audio');
    var source = dictionary && preferredPronunciation(dictionary.dataset.defaultSource);
    var audio = dictionary ? dictionaryRecording(dictionary, source) : recording && recording.querySelector('audio');
    if (dictionary && !audio) {
      stopPreviewWord();
      refreshPronunciation();
      return;
    }
    if (!audio) return;
    stopPreviewWord();
    var exception = source ? pronunciationException(source, audio) : '';
    var actual = source ? audio.dataset.dictionarySource : '';
    var state = {audio: audio, button: button, status: recording.querySelector('.word-audio-status'), restingMessage: exception};
    window.__ankiPreviewWordPlayback = state;
    button.setAttribute('aria-pressed', 'true');
    if (state.status) state.status.textContent = (exception ? exception + '；' : '') + (actual ? pronunciationName(actual) + '：' : '') + '正在播放单词发音…';
    function finish(message) {
      if (window.__ankiPreviewWordPlayback === state) stopPreviewWord(message);
    }
    audio.onended = function () { finish(''); };
    var unavailable = (actual ? pronunciationName(actual) : '单词') + '发音暂不可用，请重试' + (exception ? '（' + exception + '）' : '');
    audio.onerror = function () { finish(unavailable); };
    try {
      Promise.resolve(audio.play()).catch(function () { finish(unavailable); });
    } catch (_) { finish(unavailable); }
  }
  function refresh() {
    refreshPronunciation();
    refreshDefinitions();
    refreshForms();
    document.querySelectorAll('.vocab-front').forEach(function (card) {
      var link = card.querySelector('.dictionary-link');
      if (!link) return;
      var word = firstLine(card);
      if (word) {
        link.href = 'eudic://x-callback-url/searchword?word=' + encodeURIComponent(word) + '&x-success=anki%3A%2F%2F';
        link.setAttribute('aria-label', '在欧路词典查找 ' + word);
      } else link.removeAttribute('href');
    });
    document.querySelectorAll('.examples-section').forEach(function (section) {
      var first = section.querySelector('.sentence-jump');
      var control = section.querySelector('.source-reader');
      var label = section.querySelector('.source-reader-setting');
      if (!control || !label) return;
      label.hidden = !first;
      if (!first) return;
      var reader = preferredReader(first.dataset.reader);
      control.value = reader;
      section.querySelectorAll('.sentence-jump').forEach(function (link) {
        updateJump(link, reader);
      });
    });
  }
  // Stop playback from an older template if its webview is still alive.
  if (window.__ankiStopSentence) window.__ankiStopSentence();
  if (window.__ankiStopPreviewWord) window.__ankiStopPreviewWord();
  window.__ankiStopPreviewWord = stopPreviewWord;
  refresh();
  if (window.__ankiLibraryEventsBound) return;
  window.__ankiLibraryEventsBound = true;
  document.addEventListener('change', function (event) {
    if (event.target.matches && event.target.matches('.dictionary-audio-source')) {
      var source = event.target.value;
      if (!isPronunciation(source)) { refreshPronunciation(); return; }
      stopPreviewWord();
      window.__ankiDictionaryPronunciation = source;
      try { localStorage.setItem(pronunciationKey, source); } catch (_) {}
      refreshPronunciation();
      return;
    }
    if (!event.target.matches || !event.target.matches('.source-reader')) return;
    var reader = event.target.value;
    if (!isReader(reader)) { refresh(); return; }
    window.__ankiExamSourceReader = reader;
    try { localStorage.setItem(key, reader); } catch (_) {}
    document.querySelectorAll('.source-reader').forEach(function (control) { control.value = reader; });
    document.querySelectorAll('.sentence-jump').forEach(function (link) {
      updateJump(link, reader);
    });
  });
  if (window.addEventListener) window.addEventListener('storage', function (event) {
    if (event.key !== pronunciationKey && event.key !== null) return;
    stopPreviewWord();
    window.__ankiDictionaryPronunciation = isPronunciation(event.newValue) ? event.newValue : null;
    refreshPronunciation();
  });
  document.addEventListener('click', function (event) {
    if (!event.target.closest) return;
    var play = event.target.closest('.preview-word-play');
    if (play) { playPreviewWord(play); return; }
    var flip = event.target.closest('#preview-flip');
    if (!flip) return;
    var front = document.getElementById('preview-front');
    var back = document.getElementById('preview-back');
    if (!front || !back) return;
    stopPreviewWord();
    var showBack = flip.getAttribute('aria-pressed') !== 'true';
    front.hidden = showBack;
    back.hidden = !showBack;
    flip.setAttribute('aria-pressed', String(showBack));
    flip.textContent = showBack ? '返回正面' : '显示答案';
    refresh();
  });
})();

// 2027 admissions: first exam begins 2026-12-19 08:30 Beijing time.
// This fixed helper can also travel in Meta when Anki retains an older model.
(function () {
  var target = Date.parse("2026-12-19T08:30:00+08:00");
  var styleId = "anki-exam-countdown-layout-v2";
  // Keep the upgrade self-contained in retained models. The countdown belongs
  // to the card content, after its translated examples, rather than the window.
  var layoutCss = [
    // The client owns its reviewer shell and scrolling. In AnkiDroid #qa can
    // be nested inside #content; a zero flex basis there collapses the card.
    '.anki-countdown-content{box-sizing:border-box;display:block;flex:none;min-width:0;min-height:0;height:auto;width:100%;max-width:100%;overflow:visible}',
    '.anki-countdown-content .exam-countdown{position:static!important;inset:auto!important;z-index:auto!important;transform:none!important;box-sizing:border-box;width:fit-content!important;max-width:100%!important;margin:.35rem 0 0 auto!important;padding:0!important;border:0!important;border-radius:0!important;background:transparent!important;box-shadow:none!important;color:var(--pink,#b51c83);font-size:.8rem;line-height:1.6;text-align:right;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;pointer-events:none}'
  ].join('\n');
  function stop() {
    if (window.__ankiExamTimer) clearInterval(window.__ankiExamTimer);
    window.__ankiExamTimer = null;
  }
  function ownsHost(state) {
    return state && window.__ankiExamCountdownState === state
      && document.documentElement.contains(state.host)
      && state.content.parentElement === state.host && state.footer.parentElement === state.footerHost
      && state.content.contains(state.footer);
  }
  function release(state) {
    if (!state) return;
    if (state.observer) state.observer.disconnect();
    if (window.__ankiExamCountdownState !== state) return;
    clearInterval(state.timer);
    var activeFooter = document.querySelector('.exam-countdown');
    // A retained model may have replaced our interval. Clear that old timer
    // when no other note owns a footer, while leaving a foreign timer alone.
    if (window.__ankiExamTimer === state.timer || !activeFooter || activeFooter === state.footer) stop();
    // Remove our countdown before unwrapping, including a plain-card fallback
    // whose footerHost is the content wrapper itself.
    if (state.footer.parentElement === state.footerHost) state.footer.remove();
    if (state.content.parentElement === state.host) {
      while (state.content.firstChild) state.host.insertBefore(state.content.firstChild, state.content);
      state.content.remove();
    }
    // Older helpers may have taken over the document layout. Release only
    // the classes they owned when upgrading a still-mounted card.
    (state.classes || []).forEach(function (item) {
      if (!item.present) item.node.classList.remove(item.name);
    });
    if (document.getElementById(styleId) === state.style) {
      if (state.styleText === null) state.style.remove();
      else state.style.textContent = state.styleText;
    }
    window.__ankiExamCountdownState = null;
  }
  function mount() {
    var previous = window.__ankiExamCountdownState;
    if (previous && (!ownsHost(previous) || previous.layoutVersion !== 3)) release(previous);
    stop();
    var state = window.__ankiExamCountdownState;
    var host = document.getElementById('qa') || document.getElementById('content') || document.body;
    if (!host) return;
    var style = document.getElementById(styleId);
    var styleText = style ? style.textContent : null;
    if (!style) {
      style = document.createElement('style');
      style.id = styleId;
      (document.head || document.body).appendChild(style);
    }
    style.textContent = layoutCss;
    var content = null;
    Array.from(host.children).some(function (node) {
      if (node.classList.contains('anki-countdown-content')) { content = node; return true; }
      return false;
    });
    if (!content) {
      content = document.createElement('div');
      content.className = 'anki-countdown-content';
      // Anki iterates a live script collection. Keep the field helper before
      // the trailing card initializer when its containing card is wrapped.
      host.insertBefore(content, host.firstChild);
    }
    var footer = host.querySelector('.exam-countdown') || document.querySelector('.exam-countdown');
    if (!footer) {
      footer = document.createElement('div');
      footer.className = 'exam-countdown';
    }
    footer.setAttribute('role', 'timer');
    footer.setAttribute('aria-live', 'off');
    footer.title = '2027 考研初试：2026年12月19日 08:30（北京时间）';
    document.querySelectorAll('.exam-countdown').forEach(function (node) {
      if (node !== footer) node.remove();
    });
    Array.from(host.childNodes).forEach(function (node) {
      if (node === content || node === footer || /^(SCRIPT|STYLE|LINK)$/.test(node.nodeName)) return;
      content.appendChild(node);
    });
    var footerHost = content.querySelector('.examples-section') || content.querySelector('.vocab-back')
      || content.querySelector('.vocab-front') || content;
    footerHost.appendChild(footer);
    if (!state) {
      state = { host: host, content: content, footer: footer, footerHost: footerHost, style: style,
                styleText: styleText, layoutVersion: 3, timer: null, observer: null, observing: false };
      window.__ankiExamCountdownState = state;
      // This lifecycle is independent of either timer: it still runs when the
      // retained model replaced our interval or the target has already passed.
      state.observer = new MutationObserver(function () {
        if (window.__ankiExamCountdownState !== state) { state.observer.disconnect(); return; }
        if (!ownsHost(state)) { release(state); return; }
      });
    }
    if (!state.observing) {
      state.observer.observe(document.body, { childList: true, subtree: true });
      state.observing = true;
    }
    function render() {
      var seconds = Math.max(0, Math.ceil((target - Date.now()) / 1000));
      if (!seconds) { footer.textContent = '2027 考研初试已开始'; return false; }
      footer.textContent = '2027 考研倒计时：' + Math.floor(seconds / 86400) + '天 '
        + String(Math.floor(seconds % 86400 / 3600)).padStart(2, '0') + '时 '
        + String(Math.floor(seconds % 3600 / 60)).padStart(2, '0') + '分 '
        + String(seconds % 60).padStart(2, '0') + '秒';
      return true;
    }
    if (render()) {
      var timer = setInterval(function () {
        if (!ownsHost(state)) { release(state); return; }
        if (document.querySelector('.exam-countdown') !== footer || !render()) {
          clearInterval(timer);
          if (window.__ankiExamTimer === timer) window.__ankiExamTimer = null;
        }
      }, 1000);
      state.timer = timer;
      window.__ankiExamTimer = timer;
    }
  }
  window.__ankiExamCountdownMount = mount;
  window.__ankiExamCountdownCleanup = function () {
    var state = window.__ankiExamCountdownState;
    if (ownsHost(state)) {
      stop();
      state.observer.disconnect();
      state.observing = false;
    }
    else release(state);
  };
  window.__ankiExamCountdownResume = function () {
    var state = window.__ankiExamCountdownState;
    if (ownsHost(state)) mount();
    else release(state);
  };
  if (!window.__ankiExamCountdownLifecycleBound) {
    window.__ankiExamCountdownLifecycleBound = true;
    window.addEventListener('pagehide', function () { window.__ankiExamCountdownCleanup(); });
    window.addEventListener('pageshow', function () { window.__ankiExamCountdownResume(); });
  }
  if (document.readyState === 'loading') {
    var pendingHost = document.getElementById('qa') || document.getElementById('content') || document.body;
    window.__ankiExamCountdownPending = {
      host: pendingHost, anchor: pendingHost && (pendingHost.querySelector('.vocab-card') || pendingHost.firstElementChild)
    };
    if (!window.__ankiExamCountdownReadyBound) {
      window.__ankiExamCountdownReadyBound = true;
      document.addEventListener('DOMContentLoaded', function () {
        window.__ankiExamCountdownReadyBound = false;
        var pending = window.__ankiExamCountdownPending;
        window.__ankiExamCountdownPending = null;
        if (!pending || !pending.host || !document.documentElement.contains(pending.host)
            || pending.anchor && !pending.host.contains(pending.anchor)) return;
        window.__ankiExamCountdownMount();
      }, { once: true });
    }
  } else mount();
})();

// Rendered spans contain only validated, existing chunk IDs. Never match words
// or translations here; the shared Python renderer owns exact text/range checks.
(function () {
  function element(value) {
    return value && typeof value.closest === 'function' ? value : value && value.parentElement;
  }
  function ids(chunk) {
    var value = chunk && chunk.dataset.chunkIds;
    return typeof value === 'string' && /^\d+( \d+)*$/.test(value) ? value.split(' ') : [];
  }
  function choice(value) {
    var target = element(value);
    // Preserve source navigation, audio, controls, and disclosure behavior even
    // if a future template places one inside a chunk span.
    if (!target || typeof target.closest !== 'function' ||
        target.closest('a, button, input, select, textarea, summary, audio, video, [role="button"], [contenteditable]')) return null;
    var chunk = target.closest('.card-chunk');
    var candidates = ids(chunk);
    var side = chunk && chunk.dataset.chunkSide;
    var root = chunk && chunk.closest('.example-card');
    if (!root || !candidates.length || (side !== 'en' && side !== 'zh')) return null;
    return { root: root, ids: candidates, side: side };
  }
  function selectedIds(selected) {
    // An English overlap retains its authored first-ID priority. A Chinese
    // span can name several equally confirmed English chunks.
    var values = selected.side === 'en' ? selected.ids.slice(0, 1) : selected.ids.slice();
    return values.filter(function (id, index) { return values.indexOf(id) === index; }).sort();
  }
  function same(left, right) {
    if (!left || !right || left.root !== right.root) return false;
    var leftIds = selectedIds(left), rightIds = selectedIds(right);
    return leftIds.length === rightIds.length && leftIds.every(function (id, index) {
      return id === rightIds[index];
    });
  }
  function clear() {
    var state = window.__ankiCardChunkState;
    if (state) state.root.querySelectorAll('.card-chunk').forEach(function (chunk) {
      chunk.classList.remove('card-chunk-active');
    });
    window.__ankiCardChunkState = null;
  }
  function activate(selected, mode) {
    clear();
    var activeIds = selectedIds(selected);
    selected.root.querySelectorAll('.card-chunk').forEach(function (chunk) {
      var chunkIds = ids(chunk);
      chunk.classList.toggle('card-chunk-active', activeIds.some(function (id) {
        return chunkIds.indexOf(id) !== -1;
      }));
    });
    window.__ankiCardChunkState = { root: selected.root, ids: selected.ids, side: selected.side, mode: mode };
  }
  // Anki reuses the webview between card sides and cards. Clear old state while
  // keeping one delegated event set that can also handle newly inserted spans.
  clear();
  document.querySelectorAll('.card-chunk-active').forEach(function (chunk) {
    chunk.classList.remove('card-chunk-active');
  });
  if (window.__ankiCardChunksBound) return;
  window.__ankiCardChunksBound = true;
  var ignoreMouseUntil = 0;
  function mouse(event) {
    return (!event.pointerType || event.pointerType === 'mouse') && Date.now() >= ignoreMouseUntil;
  }
  function over(event) {
    if (!mouse(event)) return;
    var selected = choice(event.target);
    if (selected) {
      if (!same(selected, window.__ankiCardChunkState)) activate(selected, 'hover');
    } else if (window.__ankiCardChunkState && window.__ankiCardChunkState.mode === 'hover') clear();
  }
  function out(event) {
    if (!mouse(event)) return;
    var state = window.__ankiCardChunkState;
    if (state && state.mode === 'hover' && same(choice(event.target), state) &&
        !same(choice(event.relatedTarget), state)) clear();
  }
  if (window.PointerEvent) {
    document.addEventListener('pointerover', over);
    document.addEventListener('pointerout', out);
  } else {
    document.addEventListener('mouseover', over);
    document.addEventListener('mouseout', out);
    document.addEventListener('touchstart', function () { ignoreMouseUntil = Date.now() + 1000; }, { passive: true });
  }
  document.addEventListener('click', function (event) {
    var selected = choice(event.target);
    if (!selected) { clear(); return; }
    var state = window.__ankiCardChunkState;
    if (same(selected, state) && state.mode === 'tap') clear();
    else activate(selected, 'tap');
    // Capture prevents a chunk tap from reaching an Anki/card flip handler.
    // Other clicks retain their native default and propagation.
    event.preventDefault();
    event.stopPropagation();
  }, true);
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') clear();
  });
})();
