'use strict'
{
  const frame = document.querySelector('#trial-frame')
  const flip = document.querySelector('.trial button')
  const base = new URL('.',frame.src)
  let back = false
  let selection = ''
  flip.onclick = () => {
    back = !back
    flip.textContent = back ? '返回正面' : '显示答案'
    flip.setAttribute('aria-expanded',String(back))
    frame.title = 'Anki 原卡'+(back?'背面':'正面')
    frame.src = new URL(back ? 'back.html#'+encodeURIComponent(selection) : 'front.html',base)
    selection = ''
    frame.style.height = '260px'
  }
  window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow) return
    if (event.data?.type === 'trial-answer' && !back) flip.click()
    if (event.data?.type === 'trial-selection' && /^\[[A-E0-9", ]*\]$/.test(event.data.value)) selection = event.data.value
    if (event.data?.type !== 'trial-height') return
    const height = event.data.height
    if (Number.isFinite(height)) frame.style.height = Math.min(32000,Math.max(180,height+12))+'px'
  })
}
