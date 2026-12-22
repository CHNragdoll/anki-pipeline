'use strict'
{
  let frame = document.querySelector('#trial-frame')
  const flip = document.querySelector('.trial button')
  const base = new URL('.',frame.src)
  let back = false
  let selection = ''
  let timeout
  function show(answer) {
    // A new browsing context keeps late messages and history from the previous side out.
    const next = frame.cloneNode(false)
    next.title = 'Anki 原卡'+(answer?'背面':'正面')
    next.src = new URL(answer ? 'back.html#'+encodeURIComponent(selection) : 'front.html',base)
    selection = ''
    flip.disabled = true
    flip.textContent = '加载中…'
    clearTimeout(timeout)
    timeout = setTimeout(() => {
      flip.disabled = false
      flip.textContent = '重新加载'
    }, 12000)
    frame.replaceWith(next)
    frame = next
  }
  flip.onclick = () => show(!back)
  window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow) return
    if (event.data?.type === 'trial-answer' && !back) return show(true)
    if (event.data?.type === 'trial-selection' && !back && /^\[[A-E0-9", ]*\]$/.test(event.data.value)) selection = event.data.value
    if (event.data?.type !== 'trial-height') return
    const {height} = event.data
    if (!Number.isFinite(height) || height <= 0) return
    clearTimeout(timeout)
    frame.style.height = Math.max(180,height+12)+'px'
    back = event.data.back ?? frame.src.startsWith(new URL('back.html',base).href)
    flip.disabled = false
    flip.textContent = back ? '返回正面' : '显示答案'
    flip.setAttribute('aria-expanded',String(back))
  })
  // A cached frame can finish before this deferred script runs.
  frame.contentWindow.postMessage('trial-measure','*')
}
