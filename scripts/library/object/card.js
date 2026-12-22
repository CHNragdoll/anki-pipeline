'use strict'
{
  const card = document.querySelector('#object-card')
  const sound = new Audio()
  const status = card.querySelector('[role=status]')
  const reveal = card.querySelector('.reveal')
  const answer = card.querySelector('#object-answer')
  function showAnswer(visible) {
    answer.hidden = !visible
    reveal.setAttribute('aria-expanded', String(visible))
    reveal.textContent = visible ? '隐藏释义与真题' : '显示释义与真题'
  }
  for (const button of card.querySelectorAll('[data-mode-name]')) {
    button.onclick = () => {
      for (const mode of card.querySelectorAll('[data-mode-name]'))
        mode.setAttribute('aria-pressed', String(mode === button))
      reveal.hidden = button.dataset.modeName === 'read'
      showAnswer(reveal.hidden)
    }
  }
  reveal.onclick = () => showAnswer(answer.hidden)
  card.addEventListener('click', event => {
    const target = event.target
    const accent = target.closest('[data-play]')?.dataset.play
    if (accent) {
      const source = card.querySelector('#'+accent).value
      sound.src = '../../library/object/'+accent+'-'+source+'.mp3'
      status.textContent = ''
      sound.play().catch(error => {
        if (error.name !== 'AbortError') status.textContent = '发音加载失败，请切换来源重试。'
      })
    }
    const filter = target.closest('[data-sf-filter]')
    if (filter) {
      const panel = filter.closest('.sf-sense')
      const year = filter.dataset.sfFilter
      for (const button of panel.querySelectorAll('[data-sf-filter]'))
        button.setAttribute('aria-pressed', String(button === filter))
      for (const row of panel.querySelectorAll('[data-sf-year]'))
        row.hidden = year !== 'all' && row.dataset.sfYear !== year
    }
    const toggle = target.closest('[data-examples],.nameBox,.treePartCon')
    if (!toggle || target.closest('a')) return
    const tree = toggle.closest('.treePart')
    if (tree) {
      const folded = toggle.classList.toggle('folded')
      toggle.setAttribute('aria-expanded', String(!folded))
      for (let row = tree.nextElementSibling; row; row = row.nextElementSibling) row.hidden = folded
    } else {
      const group = toggle.closest('.sameRoot,.etymology')
      for (const row of group.querySelectorAll('.sentence')) {
        const cls = row.classList.contains('sameRootSent') ? 'activeSameWord' : 'activeDeriv'
        row.classList.toggle(cls,toggle.dataset.examples ? toggle.dataset.examples === 'show' : !row.classList.contains(cls))
      }
    }
  })
  card.addEventListener('keydown', event => {
    if (event.target.matches('[role=button]') && ['Enter',' '].includes(event.key)) {
      event.preventDefault()
      event.target.click()
    }
  })
  function highlight(chunk) {
    for (const node of card.querySelectorAll('.card-chunk-active')) node.classList.remove('card-chunk-active')
    if (!chunk) return
    const ids = new Set(chunk.dataset.chunkIds.split(' '))
    for (const node of chunk.closest('.example-card').querySelectorAll('[data-chunk-ids]'))
      if (node.dataset.chunkIds.split(' ').some(id => ids.has(id))) node.classList.add('card-chunk-active')
  }
  card.addEventListener('pointerover', event => highlight(event.target.closest('.example-card [data-chunk-ids]')))
  card.addEventListener('pointerleave', event => { if (event.pointerType !== 'touch') highlight(null) })
}
