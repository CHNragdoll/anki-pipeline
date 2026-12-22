// Keep the original Anki template's selected choices inside this isolated preview.
const trialStorage = {
  getItem: () => decodeURIComponent(location.hash.slice(1)) || '[]',
  setItem: (_, value) => parent.postMessage({type:'trial-selection',value},'*'),
  removeItem() {}
}
window.pycmd = command => {
  if (command === 'ans') parent.postMessage({type:'trial-answer'},'*')
}
