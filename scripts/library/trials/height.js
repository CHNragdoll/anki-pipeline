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
    parent.postMessage({type:'trial-height',height,back},'*')
  }
  new ResizeObserver(report).observe(body)
  window.addEventListener('load',report)
  window.addEventListener('pageshow',report)
  window.addEventListener('message',event => {
    if (event.source === parent && event.data === 'trial-measure') report()
  })
  document.fonts.ready.then(report)
  report()
}
