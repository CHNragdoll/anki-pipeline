'use strict'
{
  let frame = document.querySelector('#trial-frame')
  const flip = document.querySelector('.trial-flip')
  let base = new URL('.',frame.src)
  let back = false
  let selection = ''
  let previous
  let timeout
  function syncTheme() {
    // Embedded prefers-color-scheme follows the embedding element.
    frame.style.colorScheme = document.documentElement.dataset.theme
    frame.contentWindow.postMessage({type:'trial-theme', theme:document.documentElement.dataset.theme}, '*')
  }
  new MutationObserver(syncTheme).observe(document.documentElement, {attributeFilter:['data-theme']})
  function show(answer) {
    // A new browsing context keeps late messages and history from the previous side out.
    const next = frame.cloneNode(false)
    next.style.visibility = 'hidden'
    next.style.position = 'absolute'
    next.style.inset = '0 auto auto 0'
    next.title = 'Anki 原卡'+(answer?'背面':'正面')
    next.src = new URL(answer ? 'back.html?v=5#'+encodeURIComponent(selection) : 'front.html?v=5',base)
    selection = ''
    flip.disabled = true
    flip.textContent = '加载中…'
    clearTimeout(timeout)
    timeout = setTimeout(() => {
      flip.disabled = false
      flip.textContent = '重新加载'
    }, 12000)
    // Keep the previous face visible until the new one is measured in the site theme.
    if (previous) frame.remove()
    else {
      previous = frame
      previous.removeAttribute('id')
      previous.inert = true
    }
    previous.after(next)
    frame = next
  }
  const cards = document.querySelectorAll('.trial-words button')
  for (const card of cards) card.onclick = () => {
    if (card.getAttribute('aria-pressed') === 'true') return
    for (const choice of cards) choice.setAttribute('aria-pressed', String(choice === card))
    base = new URL('../'+card.dataset.card+'/', base)
    selection = ''
    show(false)
    const heading = card.closest('.heading')
    if (heading.parentElement.getBoundingClientRect().top < heading.getBoundingClientRect().top)
      window.scrollBy(0, heading.parentElement.getBoundingClientRect().top - heading.getBoundingClientRect().top)
  }
  flip.onclick = () => show(!back)
  window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow) return
    if (event.data?.type === 'trial-ready') return syncTheme()
    if (event.data?.type === 'trial-answer' && !back) return show(true)
    if (event.data?.type === 'trial-selection' && !back && /^\[[A-E0-9", ]*\]$/.test(event.data.value)) selection = event.data.value
    if (event.data?.type !== 'trial-height') return
    const {height} = event.data
    if (!Number.isFinite(height) || height <= 0) return
    if (event.data.theme !== document.documentElement.dataset.theme) return
    clearTimeout(timeout)
    previous?.remove()
    previous = null
    frame.style.removeProperty('visibility')
    frame.style.removeProperty('position')
    frame.style.removeProperty('inset')
    frame.style.height = Math.max(180,height+12)+'px'
    back = event.data.back ?? frame.src.startsWith(new URL('back.html',base).href)
    flip.disabled = false
    flip.textContent = back ? '返回正面' : '显示答案'
    flip.setAttribute('aria-expanded',String(back))
  })
  // A cached frame can finish before this deferred script runs.
  syncTheme()
  frame.contentWindow.postMessage('trial-measure','*')
}
