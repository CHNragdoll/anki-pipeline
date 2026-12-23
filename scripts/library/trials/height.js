'use strict'
{
  const body = document.body
  const back = location.pathname.endsWith('/back.html')
  // The original templates can include the question button again on the answer side.
  if (back) body.querySelectorAll('.exam-answer-action,.ap-reveal').forEach(node => node.remove())
  for (const block of body.querySelectorAll('.exam-audit pre')) block.style.maxHeight = 'none'
  const report = () => {
    const rect = body.getBoundingClientRect()
    const height = Math.ceil(rect.top + scrollY + Math.max(rect.height, body.scrollHeight))
    parent.postMessage({type:'trial-height',height,back,theme:document.documentElement.dataset.theme},'*')
  }
  new ResizeObserver(report).observe(body)
  window.addEventListener('load',report)
  window.addEventListener('pageshow',report)
  window.addEventListener('message',event => {
    if (event.source !== parent) return
    if (event.data === 'trial-measure') report()
    if (event.data?.type !== 'trial-theme') return
    const theme = event.data.theme
    if (theme !== 'dark' && theme !== 'light') return
    document.documentElement.dataset.theme = theme
    document.documentElement.dataset.studyTheme = theme
    document.documentElement.style.colorScheme = theme
    body.classList.toggle('nightMode', theme === 'dark')
    report()
  })
  parent.postMessage({type:'trial-ready'},'*')
  document.fonts.ready.then(report)
  report()
}
