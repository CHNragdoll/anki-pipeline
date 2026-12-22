'use strict'
{
  const card = document.body
  let playing
  card.addEventListener('click', event => {
    const target = event.target
    const speaker = target.closest('.phonetic-accent-icon')
    if (speaker) {
      const accent = speaker.classList.contains('phonetic-accent-uk') ? 'uk' : 'us'
      const source = card.querySelector('[data-accent-source="'+accent+'"]').value
      playing?.pause()
      playing = card.querySelector('audio[data-dictionary-accent="'+accent+'"][data-dictionary-source="'+source+'"]')
      if (playing) {
        playing.currentTime = 0
        playing.play().catch(() => { speaker.title = '请切换发音来源重试' })
      }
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
