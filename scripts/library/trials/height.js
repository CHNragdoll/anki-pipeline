'use strict'
{
  const report = () => parent.postMessage({type:'trial-height',height:Math.ceil(document.body.getBoundingClientRect().bottom)},'*')
  new ResizeObserver(report).observe(document.body)
  window.addEventListener('load',report)
}
